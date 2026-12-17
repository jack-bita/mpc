"""tests/probe/api.py — test-only routes over probe.Note, for the tenancy sweep's own tests
(backend/tests/test_tenancy_sweep.py).

Each route is built to pass the sweep, or to break one of its checks in one way:

- NoteViewSet is built the way every office route is (apps/core/api/base.py), so it shows, edits, makes and
  voids each visit's own shop's notes only, and sends them as downloads too: a CSV, in pieces and whole.
- LeakyNoteViewSet makes the mistake the sweep is there to catch: it reads its rows past the guard, so every
  shop's notes show, in its list, its detail route, its edits, its void, the note a create hands back, its
  download, its CSV export, its search, which needs a query parameter, and its plain JSON.
  LeakyNoteTextViewSet leaks the same way but shows no ids, only the texts, as a report of names and
  totals would.
- NoteFormFirstViewSet checks an edit's form before it looks for the row: the same 400 for every row.
- NoteMakerViewSet only makes notes, and names a side link a note doesn't have.
- NoteByTextViewSet finds a note by its text, a key each shop has its own of.
- NoteBulkViewSet takes a DELETE on its whole list, which the sweep has no request for.
- NoteReportViewSet answers a PDF, which the sweep can't read.
- ClosedNoteViewSet's list refuses a shop with no notes; EndlessNoteViewSet's list has a broken cursor,
  whose next page is always itself.
- NoteDiaryViewSet shows the notes of one day, as a day's report will: it needs ?date=.
- note_count is a plain view, built on no ShopViewSet, so the sweep could never call it as a shop: it must
  refuse such a route.
- ShownNoteViewSet and LeakyShownNoteViewSet open only the notes a person made, and refuse the system's to everyone,
  as the general photo address refuses a product's photo (CAT-8): guarded and not.
- DeletableNoteViewSet and LeakyDeletableNoteViewSet take a DELETE, guarded and not; LeakyNoteByTextViewSet
  crashes on a key both shops have.
- DeviceShopView, LeakyDeviceView and BlindDeviceView are device routes (apps/people/api/base.py), for the sweep's
  device check (AUTH-2): one built the usual way, one that shows every shop's name, one that shows nothing at all;
  LeakyDeviceViewSet leaks the same way, built as a ViewSet, and LeakyOpenDeviceView to anyone with no key;
  DeviceMakerView takes a POST and no GET.
- DeviceNoteView and LeakyDeviceNoteView are device routes whose address names one note (CTRL-3), as a photo's file
  does: the first finds it through the guard, so another shop's note is "not found", like an id no shop has; the
  second reads past the guard, so it shows and changes another shop's note. DeviceNoteFileView takes only a PUT,
  as the photo's file does, with no GET for its own device to look first through. DeviceShownNoteView and
  LeakyDeviceShownNoteView show only some notes of their table, those a person made (`created_by`), as the laptops'
  face route opens workers' faces and not products' photos (CAT-8): guarded and not.

tests/probe/urls.py mounts them, but for the last three, which have address lists of their own
(urls_delete.py, urls_crash.py). Only the sweep's tests use these lists.
"""

from typing import Any

from django.db import connection, models
from django.http import HttpRequest, HttpResponse, JsonResponse, StreamingHttpResponse
from rest_framework import mixins, serializers
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.viewsets import ViewSetMixin

from apps.core.api.base import SEES_THE_SIDE, CreateOnceMixin, ShopViewSet, Sight
from apps.core.api.ids import uuid7_only
from apps.core.permissions import Permission
from apps.core.tenancy import current_shop
from apps.people.api.base import DeviceView
from apps.shops.models import Shop, Side
from tests.probe.models import Note

# What each probe action needs (PPL-5): to see, for one that only shows notes; a key, for one that changes them. Every
# action of every probe route below is named here, the subclasses' own @actions included, so none is refused as
# forgotten. Which key matters little: the sweep's two visitors are the owners of their shops (backend/conftest.py),
# who hold every one.
NOTE_PERMISSIONS: dict[str, Permission | Sight] = {
    "list": SEES_THE_SIDE,
    "retrieve": SEES_THE_SIDE,
    "stream": SEES_THE_SIDE,
    "export": SEES_THE_SIDE,
    "search": SEES_THE_SIDE,
    "plain": SEES_THE_SIDE,
    "pdf": SEES_THE_SIDE,
    "day": SEES_THE_SIDE,
    "create": Permission.SETTINGS_MANAGE,
    "update": Permission.SETTINGS_MANAGE,
    "partial_update": Permission.SETTINGS_MANAGE,
    "void": Permission.SETTINGS_MANAGE,
    "clear": Permission.SETTINGS_MANAGE,
    "destroy": Permission.SETTINGS_MANAGE,
}


class NoteSerializer(serializers.ModelSerializer[Note]):
    class Meta:
        model = Note
        fields = ["id", "text"]


class NoteCreateSerializer(serializers.ModelSerializer[Note]):
    # What a create sends, as for a side (apps/shops/api/serializers.py): the id the app made, required.
    class Meta:
        model = Note
        fields = ["id", "text"]
        extra_kwargs = {"id": {"required": True, "validators": [uuid7_only]}}


class NoteViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, CreateOnceMixin[Note]):
    # Read, edited (PUT, PATCH), made once (POST, CreateOnceMixin: a repeat gets the stored note back) and
    # voided (POST on one note). DRF's edit, the void and a create's look for a repeat all read through the
    # same guard as a read, so another shop's note is "not found" whatever is sent.
    model = Note
    # A note belongs to the whole shop, not to a side.
    side_field = None
    action_permissions = NOTE_PERMISSIONS
    # Typed as any note serializer, so that LeakyNoteTextViewSet below may swap in its own.
    serializer_class: type[serializers.ModelSerializer[Note]] = NoteSerializer
    create_serializer_class = NoteCreateSerializer

    def create_row(self, data: dict[str, Any]) -> Note:
        note = Note(id=data["id"], shop_id=self.actor.shop_id, text=data["text"])
        note.save()
        return note

    @action(detail=True, methods=["post"])
    def void(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # A change to one note sent as a POST, the way voids and cancels will be: nothing is deleted or
        # replaced (rule 7, 03 §5.10). It finds its note through the route's own rows, as a payment's void will,
        # by whatever names the note in the address (`pk`, or `text` on NoteByTextViewSet).
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=False)
    def stream(self, request: Request) -> StreamingHttpResponse:
        # The notes as a download sent in pieces, the usual way to send a file (a payslip, a report): such an
        # answer has no `.content`, only its pieces. The notes are read here, inside the visit, while its shop
        # is open: pieces made later, as the answer goes out, would find the shop closed and raise.
        texts = [note.text for note in self.get_queryset()]
        return StreamingHttpResponse((f"{text}\n" for text in texts), content_type="text/csv")

    @action(detail=False)
    def export(self, request: Request) -> HttpResponse:
        # The notes as a CSV made all at once, as a report's export may answer: not JSON, and its texts written
        # with no quotes around them, one note to a line.
        return HttpResponse("\n".join(note.text for note in self.get_queryset()), content_type="text/csv")


class LeakyNoteViewSet(NoteViewSet):
    def get_queryset(self) -> models.QuerySet[Note]:
        # The leak: every shop's notes, read through the admin's door instead of the guard.
        return Note.all_shops.all()

    @action(detail=False)
    def search(self, request: Request) -> Response:
        # The same leak behind a query parameter, as a day's report needs its date: called without `text`, it
        # answers 400 and shows nothing.
        text = request.query_params.get("text")
        if not text:
            raise serializers.ValidationError({"text": "Required."})
        return Response(NoteSerializer(self.get_queryset().filter(text__contains=text), many=True).data)

    @action(detail=False)
    def plain(self, request: Request) -> JsonResponse:
        # The same leak through Django's own JsonResponse, not DRF's: it writes a letter such as é as an escape
        # code (\u00e9), not as itself, as DRF does.
        return JsonResponse({"texts": [note.text for note in self.get_queryset()]})


class NoteFormFirstViewSet(NoteViewSet):
    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # Checks what was sent before it looks for the row: an empty edit gets the same 400 whichever row it
        # names, a real one or one that doesn't exist, so it gives nothing away.
        self.get_serializer(data=request.data).is_valid(raise_exception=True)
        return super().partial_update(request, *args, **kwargs)


class NoteMakerViewSet(mixins.CreateModelMixin, ShopViewSet[Note]):
    # A route that only makes notes, and keeps ShopViewSet's default `side_field`, "side", which a note doesn't
    # have: the side check must see a route with no read too.
    model = Note
    serializer_class = NoteSerializer
    action_permissions = NOTE_PERMISSIONS


class NoteByTextViewSet(NoteViewSet):
    # A row found by a key of each shop's own, as a side could be by its letter: two shops may each have a
    # note with the same text.
    lookup_field = "text"


class NoteBulkViewSet(NoteViewSet):
    @action(detail=False, methods=["delete"])
    def clear(self, request: Request) -> Response:
        # A change sent to a whole list, which the sweep has no request for: it must say so, not pass it by.
        # It changes nothing here; the sweep never sends it.
        return Response(status=204)


class NoteReportViewSet(NoteViewSet):
    @action(detail=False)
    def pdf(self, request: Request) -> HttpResponse:
        # The notes as a PDF, as a report may come: a PDF squeezes its text, so no search of its bytes finds the
        # notes in it. This one is a stand-in, the start of a PDF file and no more: only its kind matters here.
        return HttpResponse(b"%PDF-1.7\n", content_type="application/pdf")


class ClosedNoteViewSet(NoteViewSet):
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # A list that refuses a visitor, as a route may refuse a person (PPL-5's lists narrow instead, so this
        # stands for a route of its own kind): the sweep can't look inside it. It refuses a shop that has no notes,
        # so that in its test shop A, which has one, still sees its own list, and only shop B is refused.
        if not self.get_queryset().exists():
            raise PermissionDenied
        return super().list(request, *args, **kwargs)


class EndlessNoteViewSet(NoteViewSet):
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # A broken cursor: every page names itself as the next one, so a sweep that followed pages with no
        # limit would never end. Each page shows the visit's own notes, as a real page would.
        notes = NoteSerializer(self.get_queryset(), many=True).data
        return Response({"next": request.build_absolute_uri(), "previous": None, "results": notes})


class NoteDiaryViewSet(NoteViewSet):
    @action(detail=False)
    def day(self, request: Request) -> Response:
        # The notes made on one day, as a day's report will show a day's sales: it needs ?date=, and a date with
        # no notes shows nothing, to shop A as to shop B.
        if "date" not in request.query_params:
            raise serializers.ValidationError({"date": "Required."})
        notes = self.get_queryset().filter(created_at__date=request.query_params["date"])
        return Response(NoteSerializer(notes, many=True).data)


class NoteTextSerializer(serializers.ModelSerializer[Note]):
    class Meta:
        model = Note
        fields = ["text"]


class LeakyNoteTextViewSet(LeakyNoteViewSet):
    serializer_class = NoteTextSerializer


# For address lists of their own (tests/probe/urls_delete.py, urls_crash.py), apart from tests/probe/urls.py: a
# leaky delete really deletes shop A's note, which the routes checked after it would miss, and a crash stops the
# whole check, so neither may sit among the other routes.


class _OpensOnlyMadeNotes(NoteViewSet):
    # A detail route that opens only some rows of its table: the general photo address (CTRL-3) opens a worker's face
    # and refuses a product's photo to everyone, the owner included (CAT-8). A note nobody made, the system's, is
    # refused (403), whoever asks. Shop A's own staff must still find one it opens, whichever of A's notes comes first.
    # By who made it, never by its text, which the leaky routes' edits write over as the sweep runs.
    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        note = self.get_object()
        if note.created_by_id is None:
            raise PermissionDenied
        return Response(self.get_serializer(note).data)


class ShownNoteViewSet(_OpensOnlyMadeNotes):
    pass


class LeakyShownNoteViewSet(_OpensOnlyMadeNotes):
    # The same, read past the guard: shop B's staff opens shop A's note by its id.
    def get_queryset(self) -> models.QuerySet[Note]:
        return Note.all_shops.all()


class DeletableNoteViewSet(mixins.DestroyModelMixin, NoteViewSet):
    # Takes a DELETE, which an app route never would (rule 7: nothing is deleted), so that the sweep's DELETE is
    # tried: through the guard, another shop's note is "not found".
    pass


class LeakyDeletableNoteViewSet(mixins.DestroyModelMixin, LeakyNoteViewSet):
    # The same DELETE past the guard: it deletes shop A's note when shop B asks.
    pass


class LeakyNoteByTextViewSet(LeakyNoteViewSet):
    # Finds a note by its text, past the guard: when both shops have a note with one text, it finds two, and
    # crashes (MultipleObjectsReturned).
    lookup_field = "text"


def note_count(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"count": 0})


class DeviceShopView(DeviceView):
    # A device route built the way every one is (apps/people/api/base.py), which shows what its visit really has open:
    # the shop open in Python, the sides read through the guard (which refuses while no shop is open), and who acts as
    # PostgreSQL was told (apps/core/acting.py). So a DeviceView that stopped opening its device's shop fails the
    # tests (test_device_visit_opens_its_own_shop), as a route reading through a link alone would not. It also takes a
    # POST that hands nothing back.
    def get(self, request: Request) -> Response:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT current_setting('mpc.shop_id', true), current_setting('mpc.staff_id', true), "
                "current_setting('mpc.device_id', true)"
            )
            acting_shop, acting_staff, acting_device = cursor.fetchone() or (None, None, None)
        return Response(
            {
                "shop": str(current_shop()),
                "sides": sorted(Side.objects.values_list("name", flat=True)),
                "acting_shop": acting_shop,
                "acting_staff": acting_staff,
                "acting_device": acting_device,
            }
        )

    def post(self, request: Request) -> Response:
        return Response({}, status=201)


class LeakyDeviceView(DeviceView):
    # The mistake the sweep's device check is there to catch: every shop's name, read from the Shop table, which has no
    # guard (it is the tenant itself), as a careless "which shops are there?" would.
    def get(self, request: Request) -> Response:
        return Response({"shops": [shop.name for shop in Shop.objects.all()]})


class LeakyDeviceViewSet(ViewSetMixin, DeviceView):
    # The same leak, in a device route built as a ViewSet, as sync's may be (SYNC-2): its router maps GET to `list`, so
    # the view has no `get` of its own, and a sweep that looked for one would send it nothing.
    def list(self, request: Request) -> Response:
        return Response({"shops": [shop.name for shop in Shop.objects.all()]})


class LeakyOpenDeviceView(DeviceView):
    # The same leak again, on a route a new device calls with no key (device_optional, as the start of a pairing): it
    # shows every shop's name to anyone at all, so the check's call with no key must find it.
    device_optional = True

    def get(self, request: Request) -> Response:
        return Response({"shops": [shop.name for shop in Shop.objects.all()]})


class DeviceMakerView(DeviceView):
    # A device route with a POST and no GET: shop A's own device can't look first, so the check wants a leak test of
    # its own named for it (DEVICE_ROUTES_WITHOUT_A_LOOK, backend/tests/sweep_lists.py).
    def post(self, request: Request) -> Response:
        return Response({}, status=201)


class BlindDeviceView(DeviceView):
    # Shows nothing to anyone, not even its own device: it leaks nothing, but proves nothing either.
    def get(self, request: Request) -> Response:
        return Response({})


class DeviceNoteView(DeviceView):
    # A device route whose address names one note, built the way a photo's file is (CTRL-3): it says which table the id
    # is in (`model`), and finds the note through the guard, so shop B's device asking for shop A's note gets the
    # answer an id no shop has gets. A read shows the note; a PUT writes its text, as the file's upload writes a row.
    model = Note

    def get(self, request: Request, pk: str) -> Response:
        return Response(NoteSerializer(_note(Note.objects, pk)).data)

    def put(self, request: Request, pk: str) -> Response:
        note = _note(Note.objects, pk)
        note.text = "Written by a device"
        note.save()
        return Response(status=204)


class LeakyDeviceNoteView(DeviceNoteView):
    # The mistake the sweep is there to catch: the note read past the guard, through the admin's door, so any device
    # reads and writes any shop's note by its id.
    def get(self, request: Request, pk: str) -> Response:
        return Response(NoteSerializer(_note(Note.all_shops, pk)).data)

    def put(self, request: Request, pk: str) -> Response:
        note = _note(Note.all_shops, pk)
        note.text = "Written by a device"
        note.save()
        return Response(status=204)


class DeviceNoteFileView(DeviceView):
    # A PUT and no GET, as the photo's file has: shop A's own device can't look first, so the route names its own leak
    # test, and the sweep still asks about each of A's notes as shop B's device.
    model = Note

    def put(self, request: Request, pk: str) -> Response:
        _note(Note.objects, pk)
        return Response(status=204)


class DeviceShownNoteView(DeviceNoteView):
    # A route that shows only some rows of the table it names, as the laptops' face route (PPL-14) opens a worker's face
    # and answers a product's photo as an id no shop has (CAT-8). A note nobody made, the system's, is "not found",
    # alike. Shop A's own device must still find one it is shown, whichever of A's notes comes first. By who made it,
    # never by its text, which the leaky routes' PUT writes over for every shop's notes as the sweep runs.
    def get(self, request: Request, pk: str) -> Response:
        return Response(NoteSerializer(_shown(_note(Note.objects, pk))).data)


class LeakyDeviceShownNoteView(DeviceShownNoteView):
    # The same, read past the guard: shop B's device reads shop A's shown note by its id.
    def get(self, request: Request, pk: str) -> Response:
        return Response(NoteSerializer(_shown(_note(Note.all_shops, pk))).data)


def _shown(note: Note) -> Note:
    # Only a note a person made; any other is "not found", as an id no shop has.
    if note.created_by_id is None:
        raise NotFound()
    return note


def _note(notes: models.Manager[Note], pk: str) -> Note:
    # One note by its id, through the manager given; an id it can't find is "not found", as an office route answers.
    note = notes.filter(pk=pk).first()
    if note is None:
        raise NotFound()
    return note
