"""apps/catalog/api/views.py — the catalog routes an office screen calls, under /api/v1/catalog/ (03 §5.10).

The products, as Bidhaa shows them (CAT-3): the list, with the server's search; one product's own page; and Bidhaa
mpya's one Hifadhi, a product with each kipimo and its price (CAT-4). A product's kipimo added, changed and made the
counter's first pick, and its row on a side put there and changed, each answered with its product's page (CAT-11). And
the shop's tags, which that form ticks, and Lebo za duka adds and changes (CAT-10).

Thin, as every route is (ADR-0015): the products are found and read by the selectors (apps/catalog/selectors.py).
"""

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, cast

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.http import FileResponse
from drf_spectacular.utils import extend_schema
from rest_framework import exceptions, serializers
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.catalog.api.pagination import HistoryPage, ProductPage, StoppedPage
from apps.catalog.api.serializers import (
    AddedUnitSerializer,
    ChangedPricesSerializer,
    ChangedProductSerializer,
    ChangedProductSideSerializer,
    ChangedTagSerializer,
    ChangedUnitSerializer,
    CostRowSerializer,
    NewCostSerializer,
    NewProductSerializer,
    NewProductSideSerializer,
    NewTagSerializer,
    PriceRowSerializer,
    ProductLineSerializer,
    ProductPhotoQuery,
    ProductReasonSerializer,
    ProductSerializer,
    ProductsQuery,
    RemoveProductPhotoSerializer,
    ShopTagSerializer,
    ShopTagsSerializer,
    StoppedLineSerializer,
    VersionSerializer,
)
from apps.catalog.models import Price, Product, ProductCost, ProductSide, SellingUnit, Tag
from apps.catalog.permissions import require_on_a_side_at_least
from apps.catalog.selectors import (
    ProductInFull,
    cost_history,
    on_the_list,
    price_history,
    product_in_full,
    product_lines,
    products_found,
    products_sold_on,
    shop_tags,
    stopped,
    stopped_lines,
)
from apps.catalog.services import (
    NewPrice,
    NewUnit,
    StartingSide,
    add_product_with_units,
    add_tag,
    add_unit_with_price,
    archive_product,
    bring_back_product,
    change_prices,
    change_product,
    change_product_side,
    change_selling_unit,
    change_tag,
    make_default_unit,
    put_on_side,
    remove_product_photo,
    set_cost,
    set_product_photo,
)
from apps.control.api.downloads import PHOTO_ANSWER, photo_answer
from apps.control.api.uploads import PHOTO_BODY, photo_sent
from apps.control.models import Attachment
from apps.core.api.base import SEES_THE_SIDE, CreateOnceMixin, EditMixin, ShopViewSet
from apps.core.api.ids import refusing_a_taken_id
from apps.core.permissions import Permission
from apps.people.api.serializers import PhotoQuery
from apps.people.models import StaffMember
from apps.shops.models import Shop
from apps.shops.selectors import shop_today


class ProductViewSet(CreateOnceMixin[Product], EditMixin[Product]):
    # GET products/?q=…: Bidhaa's boxes, A to Z, 50 at a time (CAT-3). GET products/{id}/: one product's own page
    # (CAT-4). POST products/: Bidhaa mpya's one Hifadhi, answered with the new product's page (CAT-4). PATCH
    # products/{id}/: Badilisha's one Hifadhi, by the version its page was read at, answered with its page (CAT-9).
    # POST products/{id}/archive/ and bring-back/: Acha kuuza and Rudisha, each with why, answered with its page.
    # PUT and GET products/{id}/photo/, POST products/{id}/remove-photo/: its photo set, opened and taken off (CAT-8).
    # GET products/stopped/: Zisizouzwa tena, the stopped products, newest stop first, 50 at a time (CAT-9).
    # POST products/{id}/prices/ and cost/: Badilisha bei and Bei ya kununua, each answered with its page (CAT-5).
    # GET products/{id}/price-history/ and cost-history/: Historia ya bei's two lists, newest day first (CAT-5).
    model = Product
    # A product has no one side: it is the whole shop's, sold on one side or more (ProductSide). So the base keeps none
    # of its rows by a side link, and base_rows below keeps them to the sides they are sold on instead (CAT-1's note).
    side_field = None
    # Seeing the products asks no key of its own: whoever works on a side sees what is sold there, as the counter shows
    # every seller the same names and prices (CAT-3); and a product's own page, kept to the same sides (CAT-4). A
    # suspended person holds no key, so sees no side, and none. Adding one asks product.manage, here on a side at least
    # (check_side_permission below), and in the service with price.change on every side it starts on. Changing one
    # asks it here on a side at least too, and in the service on every side it is sold on (CAT-9).
    action_permissions = {
        "list": SEES_THE_SIDE,
        "retrieve": SEES_THE_SIDE,
        "create": Permission.PRODUCT_MANAGE,
        "partial_update": Permission.PRODUCT_MANAGE,
        "archive": Permission.PRODUCT_MANAGE,
        "bring_back": Permission.PRODUCT_MANAGE,
        "stopped": SEES_THE_SIDE,
        # A product's photo (CAT-8): set and taken off with product.manage, on a side at least here and on every side it
        # is sold on in the service, as Badilisha; opened by whoever sees the product, as its box shows it to them.
        "photo": Permission.PRODUCT_MANAGE,
        "remove_photo": Permission.PRODUCT_MANAGE,
        "photo_file": SEES_THE_SIDE,
        # Its prices (CAT-5): with price.change, on a side at least here and on every side it is sold on in the
        # service, as one price serves every side. Its buying price is behind cost.view, the key that sees it, and
        # price.change too, both on a side at least here and on every side in the service (set_cost).
        "prices": Permission.PRICE_CHANGE,
        "cost": Permission.COST_VIEW,
        # Historia ya bei (CAT-5): its prices for whoever sees the product, as today's are on Bidhaa; its buying
        # prices behind cost.view, on a side at least here, before any row is read, and on every side in the read.
        "price_history": SEES_THE_SIDE,
        "cost_history": Permission.COST_VIEW,
    }
    create_serializer_class = NewProductSerializer
    edit_serializer_class = ChangedProductSerializer
    pagination_class = ProductPage

    def get_serializer_class(self) -> type[serializers.BaseSerializer[Any]]:
        # The list's boxes (CAT-3); else a product's page, which a create answers too (CAT-4). Read by drf-spectacular
        # for each action's answer, so the app's types know both.
        return ProductLineSerializer if self.action == "list" else ProductSerializer

    def get_serializer(self, *args: Any, **kwargs: Any) -> serializers.BaseSerializer[Any]:
        # CreateOnceMixin answers with get_serializer(product): the product made, or the one a first send made. Given
        # as its page shows it, so Hifadhi's answer is what a tap on its box reads.
        if args and isinstance(args[0], Product):
            return ProductSerializer(self.in_full(args[0]), *args[1:], **kwargs)
        return super().get_serializer(*args, **kwargs)

    def base_rows(self) -> QuerySet[Product]:
        # Only the products sold on a side the person sees: a Vyakula seller never sees a Dawa-only product. Here, not
        # in list(), so every read of the route keeps to it, CAT-4's page of one product too (get_queryset builds on
        # this). The base then shows them only to whoever sees a side at all.
        return products_sold_on(super().base_rows(), self.visible_sides(self.request))

    @extend_schema(parameters=[ProductsQuery], responses=ProductLineSerializer(many=True))
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        query = ProductsQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        found = products_found(on_the_list(self.get_queryset()), query.validated_data.get("q", ""))
        # cast: the page class named above; DRF types its paginator as any page's, and a page that may be no page.
        pages = cast(ProductPage, self.paginator)
        pages.close = found.close
        # For Bidhaa's link to Zisizouzwa tena: the stopped products the same person sees, one count (CAT-9). Only on
        # the first page, the one Bidhaa reads it from: a later page, asked as the person scrolls, says 0 and spares
        # the count's query.
        if pages.cursor_query_param not in request.query_params:
            pages.stopped = stopped(self.get_queryset()).count()
        page = cast("list[Product]", self.paginate_queryset(found.products))
        today = shop_today(Shop.objects.get(pk=self.actor.shop_id))
        lines = product_lines(page, sides=self.visible_sides(request), today=today)
        return self.get_paginated_response(ProductLineSerializer(lines, many=True).data)

    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # Found among the products sold on a side the person sees (base_rows): any other, of this shop or another, is
        # "not found", as if it were not there (03 §5.4). An archived one too, as CAT-9's list opens its page.
        return Response(self.get_serializer(self.get_object()).data)

    def check_side_permission(self, request: Request, side_id: uuid.UUID | None) -> None:
        # A product belongs to the whole shop, so the base asks a create's key on the whole shop, where an Order writer
        # on Vyakula alone doesn't hold it, and would refuse even a Vyakula product (02 §6; Jack, CAT-1: B). A create
        # asks it on a side at least instead: someone who holds it nowhere is refused once the form's shape is checked
        # (CreateOnceMixin._create reads the form first, to find the new row's side), before the service is called; and
        # the service asks it, with price.change, on every side the product starts on. A form of the wrong shape is
        # answered 400 even to someone without the key, which tells them nothing: its sides and tags are found only
        # among those they may see. A create sent again is a read (CreateOnceMixin._replay), as the base answers it.
        # A change (CAT-9) the same: on a side at least here, so a person with the key nowhere is refused before the
        # form is read; on every side the product is sold on in the service, which an Order writer on Vyakula alone
        # holds for Pumba, and not for the lick, which Dawa sells too.
        keys = _ASKED_ON_A_SIDE_AT_LEAST.get(self.action or "")
        if keys is not None and side_id is None and not self._replaying:
            _on_a_side_at_least(self, *keys)
            return
        super().check_side_permission(request, side_id)

    def create_row(self, data: dict[str, Any]) -> Product:
        # The sides and tags are the visit's shop's, the sides among those the person sees (NewProductSerializer);
        # add_product_with_units asks who may, and refuses with its codes, each kipimo's under its place
        # (units.1.factor).
        # cast: the login leaves the staff member acting in `request.auth`, which mypy reads as an Actor.
        return add_product_with_units(
            Shop.objects.get(pk=self.actor.shop_id),
            product_id=data["id"],
            name=data["name"],
            base_unit=data["base_unit"],
            sides=[StartingSide(side) for side in data["sides"]],
            units=[
                NewUnit(
                    unit_id=unit["id"],
                    price_id=unit["price_id"],
                    name=unit["name"],
                    word_one=unit["word_one"],
                    word_many=unit["word_many"],
                    factor=unit["factor"],
                    retail=unit["retail"],
                    is_weighed=unit["is_weighed"],
                    jumla=unit["jumla"],
                    floor=unit["floor"],
                )
                for unit in data["units"]
            ],
            by=cast(StaffMember, self.actor),
            tags=data["tags"],
            other_names=data["other_names"],
            tracks_batches=data["tracks_batches"],
            prescription_only=data["prescription_only"],
        )

    def edit_row(self, row: Product, data: dict[str, Any]) -> Product:
        # Badilisha's fields as sent; the barcodes as they are, as the form doesn't hold them (scanning is Later).
        # change_product asks who may on every side, refuses a stale version (409), an archived product, a taken or
        # blank name and a base unit kept, each with its code beside its box, and the seed's products on the demo.
        return change_product(
            row,
            version=data["version"],
            name=data["name"],
            other_names=data["other_names"],
            base_unit=data["base_unit"],
            barcodes=row.barcodes,
            tracks_batches=data["tracks_batches"],
            prescription_only=data["prescription_only"],
            tags=data["tags"],
            # cast: the login leaves the staff member acting in `request.auth`, which mypy reads as an Actor.
            by=cast(StaffMember, self.actor),
        )

    @extend_schema(responses=StoppedLineSerializer(many=True))
    @action(detail=False, methods=["get"], pagination_class=StoppedPage)
    def stopped(self, request: Request) -> Response:
        # Zisizouzwa tena: the stopped products sold on a side the person sees (base_rows), newest stop first, in pages
        # of their own (StoppedPage), never by the name, which stopped products can share. Each opens its page, with
        # Rudisha.
        page = cast("list[Product]", self.paginate_queryset(stopped(self.get_queryset())))
        lines = stopped_lines(page, sides=self.visible_sides(request))
        return self.get_paginated_response(StoppedLineSerializer(lines, many=True).data)

    # Each names what it takes and answers, or the API's description would read the POST as an add (RouteSchema).
    @extend_schema(request=ProductReasonSerializer, responses=ProductSerializer)
    @action(detail=True, methods=["post"])
    def archive(self, request: Request, pk: str | None = None) -> Response:
        # Acha kuuza: off Bidhaa and every side's counter, never deleted (rule 7). Who may, why, the version and the
        # demo's seed are the service's (archive_product).
        return self._acted(request, archive_product)

    @extend_schema(request=ProductReasonSerializer, responses=ProductSerializer)
    @action(detail=True, methods=["post"], url_path="bring-back")
    def bring_back(self, request: Request, pk: str | None = None) -> Response:
        # Rudisha: back on the sides it was sold on; a name an active product took since is refused beside the name.
        return self._acted(request, bring_back_product)

    # Piga picha and Chagua picha (CAT-8): the body is the photo itself, as the phone shrank it, with no form around it,
    # as a worker's (PPL-9). PUT, as a photo sent twice is one photo: its id, made on the phone, is in the address after
    # the ?, as the tenancy sweep calls a route whose path names one row, and no more; beside it, the photo it replaces,
    # the one the page showed: a newer one is 409 version_conflict, and stays. Who may, the demo, a stopped product and
    # the old photo's end are set_product_photo's. Answers with the product's page, its photo included.
    @extend_schema(parameters=[PhotoQuery], request=PHOTO_BODY, responses=ProductSerializer)
    @action(detail=True, methods=["put"])
    def photo(self, request: Request, pk: str | None = None) -> Response:
        # The product first, among those sold on a side the person sees, so another shop's, or one on a side they don't
        # see, is "not found" before anything sent is read; then the id; the body last, its length before a byte of it
        # (photo_sent).
        product = self.get_object()
        asked = PhotoQuery(data=request.query_params)
        asked.is_valid(raise_exception=True)
        content = photo_sent(request)
        with refusing_a_taken_id(Attachment):
            changed = set_product_photo(
                product,
                photo_id=asked.validated_data["photo"],
                instead_of=asked.validated_data["instead_of"],
                content=content,
                by=self._by(),
            )
        return Response(self.get_serializer(changed).data)

    # The photo itself, for the page's Picha card and the box on Bidhaa (CAT-8): the GET of the same address. Kept to
    # the products the person sees (get_object), as the general file route can't be (control's own_route), so a Vyakula
    # seller never opens a Dawa product's photo. Asked by its id, as the screens ask, only while the product still
    # shows that photo, which the browser may then keep; with no id, the photo it shows now, never kept.
    @extend_schema(parameters=[ProductPhotoQuery], responses=PHOTO_ANSWER)
    @photo.mapping.get
    def photo_file(self, request: Request, pk: str | None = None) -> FileResponse:
        product = self.get_object()
        asked = ProductPhotoQuery(data=request.query_params)
        asked.is_valid(raise_exception=True)
        wanted = asked.validated_data["photo"]
        photo = product.photo
        # A photo it no longer shows is not handed out, even by its own id: a page read before a newer one would get
        # the newer one under the old id, kept for a year. Said as for a photo no shop has.
        if photo is None or (wanted is not None and photo.pk != wanted):
            raise exceptions.NotFound("No photo with this id here.", code="attachment.not_found")
        return photo_answer(photo, may_keep=wanted is not None)

    # Ondoa picha (CAT-8), of the photo the page shows: a newer one is 409 version_conflict, and stays.
    @extend_schema(request=RemoveProductPhotoSerializer, responses=ProductSerializer)
    @action(detail=True, methods=["post"], url_path="remove-photo")
    def remove_photo(self, request: Request, pk: str | None = None) -> Response:
        product = self.get_object()
        sent = RemoveProductPhotoSerializer(data=request.data)
        sent.is_valid(raise_exception=True)
        done = remove_product_photo(
            product, photo_id=sent.validated_data["photo"], reason=sent.validated_data["reason"], by=self._by()
        )
        return Response(self.get_serializer(done).data)

    # Badilisha bei (CAT-5): new prices for the vipimo whose boxes changed, all from one day, all or none. Who may, the
    # day, the demo and each kipimo's mistakes are change_prices's, each said beside its box (`prices.1.floor`).
    @extend_schema(request=ChangedPricesSerializer, responses=ProductSerializer)
    @action(detail=True, methods=["post"])
    def prices(self, request: Request, pk: str | None = None) -> Response:
        # The product first, among those sold on a side the person sees, so another is "not found" before anything
        # sent is read, as for every action here.
        product = self.get_object()
        sent = ChangedPricesSerializer(data=request.data)
        sent.is_valid(raise_exception=True)
        data = sent.validated_data
        rows = data["prices"]

        def sent_before() -> bool:
            # The send's first price, saved on this product: the same Sheet sent again, its answer lost (ADR-0007). Its
            # first id names the send, as CreateOnceMixin's id names a create; one of another product's is no repeat,
            # and the service says it is taken.
            return (
                bool(rows)
                and Price.objects.filter(pk=rows[0]["price_id"], selling_unit__product_id=product.pk).exists()
            )

        def act() -> None:
            change_prices(
                product,
                effective_from=data["effective_from"],
                note=data["note"],
                prices=[
                    NewPrice(
                        unit_id=row["unit"],
                        price_id=row["price_id"],
                        retail=row["retail"],
                        jumla=row["jumla"],
                        floor=row["floor"],
                    )
                    for row in rows
                ],
                by=self._by(),
            )

        return self._once(product, sent_before, act)

    # Bei ya kununua (CAT-5): the buying price per base unit from a day. Who may (cost.view and price.change on every
    # side), the day, the demo and the amount are set_cost's.
    @extend_schema(request=NewCostSerializer, responses=ProductSerializer)
    @action(detail=True, methods=["post"])
    def cost(self, request: Request, pk: str | None = None) -> Response:
        product = self.get_object()
        sent = NewCostSerializer(data=request.data)
        sent.is_valid(raise_exception=True)
        data = sent.validated_data

        def sent_before() -> bool:
            # This product's buying price with the send's id: the same Sheet sent again.
            return ProductCost.objects.filter(pk=data["id"], product_id=product.pk).exists()

        def act() -> None:
            # An id another shop's row holds is found only by the insert (refusing_a_taken_id); one this shop's other
            # product holds, by set_cost's own check, which calls it "unique": both said as the id taken (03 §5.4).
            with refusing_a_taken_id(ProductCost), _id_said_as_taken():
                set_cost(
                    product, cost_id=data["id"], cost=data["cost"], effective_from=data["effective_from"], by=self._by()
                )

        return self._once(product, sent_before, act)

    # Historia ya bei's prices (CAT-5): every price of the product's vipimo, newest day first, 50 at a time.
    @extend_schema(responses=PriceRowSerializer(many=True))
    @action(detail=True, methods=["get"], url_path="price-history", pagination_class=HistoryPage)
    def price_history(self, request: Request, pk: str | None = None) -> Response:
        # The page class itself: DRF's helper is typed for the route's own rows, products, and these are prices.
        pages = cast(HistoryPage, self.paginator)
        page = pages.paginate_queryset(price_history(self.get_object()), request, view=self)
        return self.get_paginated_response(PriceRowSerializer(page, many=True).data)

    # Historia ya bei's buying prices (CAT-5): the same way, only to whoever holds cost.view on every side the product
    # is sold on (cost_history asks), so a seller never reads what the shop paid (spec §6, 02 §17).
    @extend_schema(responses=CostRowSerializer(many=True))
    @action(detail=True, methods=["get"], url_path="cost-history", pagination_class=HistoryPage)
    def cost_history(self, request: Request, pk: str | None = None) -> Response:
        pages = cast(HistoryPage, self.paginator)
        page = pages.paginate_queryset(cost_history(self.get_object(), by=self._by()), request, view=self)
        return self.get_paginated_response(CostRowSerializer(page, many=True).data)

    def _once(self, product: Product, sent_before: Callable[[], bool], act: Callable[[], None]) -> Response:
        # Saves once however often the same send arrives, and answers with the page either way, as CreateOnceMixin
        # does for a create. Looked for first; then, if the save is refused, looked for again: another copy of this
        # very send, sent at the same moment, may have saved while this one was busy, and its clash is no mistake of
        # the person's. Its own transaction (a savepoint inside a test's), so a refusal undoes only this part.
        if not sent_before():
            try:
                with transaction.atomic():
                    act()
            except ValidationError, IntegrityError:
                if not sent_before():
                    raise
        return Response(self.get_serializer(product).data)

    def _acted(self, request: Request, act: Callable[..., Product]) -> Response:
        # The product, found among those sold on a side the person sees (get_object): another is "not found", read
        # before the form, so it tells nothing of another shop's.
        product = self.get_object()
        sent = ProductReasonSerializer(data=request.data)
        sent.is_valid(raise_exception=True)
        done = act(product, version=sent.validated_data["version"], reason=sent.validated_data["reason"], by=self._by())
        return Response(self.get_serializer(done).data)

    def _by(self) -> StaffMember:
        # cast: the login leaves the staff member acting in `request.auth`, which mypy reads as an Actor.
        return cast(StaffMember, self.actor)

    def in_full(self, product: Product) -> ProductInFull:
        return _page_of(self, product)


# The changes to a product a person may start with their keys on one side, as a product has no one side; the service
# then asks them on every side the product starts on or is sold on (Jack, CAT-1: B). Its prices with price.change, and
# its buying price with cost.view and price.change both, as set_cost asks (CAT-5).
_ASKED_ON_A_SIDE_AT_LEAST: dict[str, tuple[Permission, ...]] = {
    "create": (Permission.PRODUCT_MANAGE,),
    "partial_update": (Permission.PRODUCT_MANAGE,),
    "archive": (Permission.PRODUCT_MANAGE,),
    "bring_back": (Permission.PRODUCT_MANAGE,),
    "photo": (Permission.PRODUCT_MANAGE,),
    "remove_photo": (Permission.PRODUCT_MANAGE,),
    "prices": (Permission.PRICE_CHANGE,),
    "cost": (Permission.COST_VIEW, Permission.PRICE_CHANGE),
    "cost_history": (Permission.COST_VIEW,),
}


def _on_a_side_at_least(view: ShopViewSet[Any], *keys: Permission) -> None:
    # Each of `keys` on a side at least: someone who holds one nowhere is refused before the service is called, which
    # asks them on every side the product is sold on (Jack, CAT-1: B). None: held on every side.
    for key in keys:
        held_on = view.held.sides_with(key)
        if held_on is not None and not held_on:
            # English for the logs; the screens translate the code (ADR-0032).
            raise exceptions.PermissionDenied(f"This person may not {key} on any side.")


@contextmanager
def _id_said_as_taken() -> Iterator[None]:
    # set_cost's full_clean finds an id this shop's row holds, and calls it "unique": said as the id taken, the same
    # code another shop's row gets, so the answer tells nothing of whose it is (03 §5.4). Its other mistakes stay.
    try:
        yield
    except ValidationError as refused:
        if not hasattr(refused, "error_dict") or "id" not in refused.error_dict:
            raise
        problems = dict(refused.error_dict)
        problems["id"] = [ValidationError("This id is already in use.", code="id.taken")]
        raise ValidationError(problems) from None


def _page_of(view: ShopViewSet[Any], product: Product) -> ProductInFull:
    # The product as its page shows it, on the shop's today, with only the sides the person sees, and what they may do
    # (CAT-9, CAT-11): every change to a product or its kipimo answers with it, so the page shows the change at once.
    today = shop_today(Shop.objects.get(pk=view.actor.shop_id))
    return product_in_full(
        product, sides=view.visible_sides(view.request), today=today, by=cast(StaffMember, view.actor)
    )


class SellingUnitViewSet(CreateOnceMixin[SellingUnit], EditMixin[SellingUnit]):
    # POST units/: + Ongeza kipimo, the kipimo and its price from today, once however often it is sent. PATCH
    # units/{id}/: its Badilisha, Acha kipimo hiki and Rudisha, by the version its Sheet opened on. POST
    # units/{id}/make-default/: Fanya cha kwanza, by version (CAT-11). Each answers with its product's page. No read of
    # its own: the product's page shows each kipimo.
    model = SellingUnit
    # A kipimo has no side: it is sold on every side its product is. So the base keeps none of its rows by a side link,
    # and base_rows below keeps them to the products sold on a side the person sees.
    side_field = None
    # Each asks product.manage, here on a side at least (check_side_permission below), and in the service on every
    # side the product is sold on, with price.change for the add, which types a price.
    action_permissions = {
        "create": Permission.PRODUCT_MANAGE,
        "partial_update": Permission.PRODUCT_MANAGE,
        "make_default": Permission.PRODUCT_MANAGE,
    }
    create_serializer_class = AddedUnitSerializer
    edit_serializer_class = ChangedUnitSerializer

    def get_serializer_class(self) -> type[serializers.BaseSerializer[Any]]:
        # Every action answers with the product's page, read by drf-spectacular for each answer's type.
        return ProductSerializer

    def get_serializer(self, *args: Any, **kwargs: Any) -> serializers.BaseSerializer[Any]:
        # A kipimo given, as CreateOnceMixin and EditMixin give the one made or changed: its product's page, read again
        # after the change, so the answer is what a new read of the page would be.
        if args and isinstance(args[0], SellingUnit):
            product = Product.objects.get(pk=args[0].product_id)
            return ProductSerializer(_page_of(self, product), *args[1:], **kwargs)
        return super().get_serializer(*args, **kwargs)

    def base_rows(self) -> QuerySet[SellingUnit]:
        # The kipimo of products sold on a side the person sees, as the products' own route keeps to: any other is
        # "not found", as if it were not there (03 §5.4).
        sold = products_sold_on(Product.objects.all(), self.visible_sides(self.request))
        return super().base_rows().filter(product_id__in=sold.values("pk"))

    def check_side_permission(self, request: Request, side_id: uuid.UUID | None) -> None:
        # A kipimo has no side, so the base would ask the key on the whole shop, where an Order writer on Vyakula alone
        # doesn't hold it, and would refuse even Pumba's kilo. On a side at least instead, as a product's change is;
        # the service asks it on every side the product is sold on. A create sent again is a read, as the base answers.
        if self._replaying:
            super().check_side_permission(request, side_id)
            return
        self.permission_needed()
        _on_a_side_at_least(self, Permission.PRODUCT_MANAGE)

    def create_row(self, data: dict[str, Any]) -> SellingUnit:
        # The product is one sold on a side the person sees (ProductField); add_unit_with_price asks who may, and
        # refuses with its codes, each beside its box.
        return add_unit_with_price(
            data["product"],
            NewUnit(
                unit_id=data["id"],
                price_id=data["price_id"],
                name=data["name"],
                word_one=data["word_one"],
                word_many=data["word_many"],
                factor=data["factor"],
                retail=data["retail"],
                is_weighed=data["is_weighed"],
                jumla=data["jumla"],
                floor=data["floor"],
            ),
            by=self._by(),
        )

    def edit_row(self, row: SellingUnit, data: dict[str, Any]) -> SellingUnit:
        # The Sheet's fields as sent; the barcode as it is, as the Sheet doesn't hold it (scanning is Later).
        # change_selling_unit asks who may on every side, refuses a stale version (409), a stopped product, a stopped
        # first pick and a taken or blank name, each beside its box, and the seed's products on the demo.
        return change_selling_unit(
            row,
            version=data["version"],
            name=data["name"],
            word_one=data["word_one"],
            word_many=data["word_many"],
            is_weighed=data["is_weighed"],
            barcode=row.barcode,
            status=data["status"],
            by=self._by(),
        )

    @extend_schema(request=VersionSerializer, responses=ProductSerializer)
    @action(detail=True, methods=["post"], url_path="make-default")
    def make_default(self, request: Request, pk: str | None = None) -> Response:
        # Fanya cha kwanza: the kipimo found among those the person sees (get_object), before the form is read. Who
        # may, the version and the demo's seed are the service's (make_default_unit).
        unit = self.get_object()
        sent = VersionSerializer(data=request.data)
        sent.is_valid(raise_exception=True)
        done = make_default_unit(unit, version=sent.validated_data["version"], by=self._by())
        return Response(self.get_serializer(done).data)

    def _by(self) -> StaffMember:
        # cast: the login leaves the staff member acting in `request.auth`, which mypy reads as an Actor.
        return cast(StaffMember, self.actor)


class ProductSideViewSet(CreateOnceMixin[ProductSide], EditMixin[ProductSide]):
    # POST product-sides/: + Weka upande, the product on one more side, once however often it is sent. PATCH
    # product-sides/{id}/: a side's Badilisha, its shelf, its reorder level, Ondoa upande huu and Rudisha upande huu, by
    # the version its Sheet opened on (CAT-11). Each answers with the product's page. No read of its own: the product's
    # page shows each row.
    model = ProductSide
    # A row is one side's: the base asks the key on that side, for the side a create names and the side a row is on,
    # and keeps every read to the sides the person sees (get_queryset), a row on another "not found".
    side_field = "side"
    # product.manage on that side alone, as a side's shelf is its own business (Jack, CAT-1: B): an Order writer on
    # Vyakula fixes the lick's Vyakula row, though Dawa sells it too. The service asks it again.
    action_permissions = {
        "create": Permission.PRODUCT_MANAGE,
        "partial_update": Permission.PRODUCT_MANAGE,
    }
    create_serializer_class = NewProductSideSerializer
    edit_serializer_class = ChangedProductSideSerializer

    def get_serializer_class(self) -> type[serializers.BaseSerializer[Any]]:
        # Every action answers with the product's page, read by drf-spectacular for each answer's type.
        return ProductSerializer

    def get_serializer(self, *args: Any, **kwargs: Any) -> serializers.BaseSerializer[Any]:
        # A row given, as CreateOnceMixin and EditMixin give the one made or changed: its product's page, read again.
        if args and isinstance(args[0], ProductSide):
            product = Product.objects.get(pk=args[0].product_id)
            return ProductSerializer(_page_of(self, product), *args[1:], **kwargs)
        return super().get_serializer(*args, **kwargs)

    def base_rows(self) -> QuerySet[ProductSide]:
        # The rows of products sold on a side the person sees, whose page the answer is: a row on a seen side of a
        # product sold only elsewhere would answer with a page the person may not read. So such a row, switched off, is
        # switched on again by someone who sees a side the product is sold on.
        sold = products_sold_on(Product.objects.all(), self.visible_sides(self.request))
        return super().base_rows().filter(product_id__in=sold.values("pk"))

    def create_row(self, data: dict[str, Any]) -> ProductSide:
        # put_on_side asks the key on the side again, refuses a stopped product, a side it is on already and the
        # seed's products on the demo, and a level below 0 beside its box.
        return put_on_side(
            data["product"],
            data["side"],
            row_id=data["id"],
            by=cast(StaffMember, self.actor),
            shelf_label=data["shelf_label"],
            reorder_level=data["reorder_level"],
            reorder_qty=data["reorder_qty"],
        )

    def edit_row(self, row: ProductSide, data: dict[str, Any]) -> ProductSide:
        # change_product_side refuses a stale version (409), a stopped product, the last side switched off (beside
        # sold_here), a level below 0, and the seed's products on the demo.
        return change_product_side(
            row,
            version=data["version"],
            sold_here=data["sold_here"],
            shelf_label=data["shelf_label"],
            reorder_level=data["reorder_level"],
            reorder_qty=data["reorder_qty"],
            by=cast(StaffMember, self.actor),
        )


class TagViewSet(CreateOnceMixin[Tag], EditMixin[Tag]):
    # GET tags/: the shop's Lebo, for Bidhaa mpya's form to tick (CAT-4) and for Lebo za duka, with whether the person
    # may add one and change one (CAT-10). POST tags/: + Ongeza lebo, once however often it is sent. PATCH tags/{id}/:
    # a lebo's Badilisha, its name and synonyms, by the version its Sheet opened on. Each change answers with the tag.
    model = Tag
    # A tag is the whole shop's: one list of words serves both sides' searches (CAT-1). Whoever sees a side sees every
    # one; whoever sees none, as a person suspended, sees none (the base's get_queryset).
    side_field = None
    # Seeing them asks no key of its own, as seeing the products doesn't (CAT-3). Adding and changing one ask
    # product.manage, here on a side at least (check_side_permission below), and in the service: on a side at least to
    # add, on every side of the shop to change.
    action_permissions = {
        "list": SEES_THE_SIDE,
        "create": Permission.PRODUCT_MANAGE,
        "partial_update": Permission.PRODUCT_MANAGE,
    }
    create_serializer_class = NewTagSerializer
    edit_serializer_class = ChangedTagSerializer
    # In one answer, never in pages: a shop holds dozens of words, and the form and the page show them all at once.
    pagination_class = None

    def get_serializer_class(self) -> type[serializers.BaseSerializer[Any]]:
        # A change answers with the tag as Lebo za duka shows it, read by drf-spectacular for each answer's type.
        return ShopTagSerializer

    @extend_schema(responses=ShopTagsSerializer)
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # The person's keys, read once by the base (self.held), for both questions.
        found = shop_tags(self.get_queryset(), by=cast(StaffMember, self.actor), held=self.held)
        return Response(ShopTagsSerializer(found).data)

    def check_side_permission(self, request: Request, side_id: uuid.UUID | None) -> None:
        # A tag has no side, so the base would ask the key on the whole shop, where an Order writer on Vyakula alone
        # doesn't hold it, and would refuse even adding Nguruwe. On a side at least instead, so someone who holds it
        # nowhere is refused before the service is called: a change before its form is read, an add once its form's
        # shape is checked (CreateOnceMixin._create reads the form first, to find the new row's side), so a form of the
        # wrong shape is answered 400 even to them, which tells them nothing, as on the products' route. The service
        # asks its own rule (add_tag, change_tag). Asked through add_tag's own function, with the keys the visit read
        # once (self.held), the one the page's may_add asks too, so the route, the button and the service can never
        # drift apart (CAT-10's review). A create sent again is a read, as the base answers it.
        if self._replaying:
            super().check_side_permission(request, side_id)
            return
        self.permission_needed()
        require_on_a_side_at_least(cast(StaffMember, self.actor), keys=(Permission.PRODUCT_MANAGE,), held=self.held)

    def create_row(self, data: dict[str, Any]) -> Tag:
        # add_tag trims and tidies, asks who may, and refuses a blank or taken name beside it.
        # cast: the login leaves the staff member acting in `request.auth`, which mypy reads as an Actor.
        return add_tag(
            Shop.objects.get(pk=self.actor.shop_id),
            tag_id=data["id"],
            group=data["group"],
            name=data["name"],
            synonyms=data["synonyms"],
            by=cast(StaffMember, self.actor),
        )

    def edit_row(self, row: Tag, data: dict[str, Any]) -> Tag:
        # change_tag asks who may on every side of the shop, refuses a stale version (409), a blank or taken name beside
        # it, and the seed's tags on the demo. Its group stays.
        return change_tag(
            row,
            version=data["version"],
            name=data["name"],
            synonyms=data["synonyms"],
            by=cast(StaffMember, self.actor),
        )
