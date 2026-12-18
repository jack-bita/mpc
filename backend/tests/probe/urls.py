"""tests/probe/urls.py — a test-only address list, for the tenancy sweep's own tests: the probe's routes
(tests/probe/api.py) under api/, as the app's own would be, some of them mounted in the awkward ways a real
address list could be. A test switches to it through the ROOT_URLCONF setting; config/urls.py never mounts it."""

from django.urls import include, path, re_path
from rest_framework.routers import SimpleRouter

from tests.probe.api import (
    BlindDeviceView,
    ClosedNoteViewSet,
    DeviceMakerView,
    DeviceNoteFileView,
    DeviceNoteView,
    DeviceShopView,
    DeviceShownNoteView,
    EndlessNoteViewSet,
    LeakyDeviceNoteView,
    LeakyDeviceShownNoteView,
    LeakyDeviceView,
    LeakyDeviceViewSet,
    LeakyNoteTextViewSet,
    LeakyNoteViewSet,
    LeakyOpenDeviceView,
    LeakyShownNoteViewSet,
    NoteBulkViewSet,
    NoteByTextViewSet,
    NoteDiaryViewSet,
    NoteFormFirstViewSet,
    NoteMakerViewSet,
    NoteReportViewSet,
    NoteViewSet,
    ShownNoteViewSet,
    note_count,
)

router = SimpleRouter()
router.register("notes", NoteViewSet, basename="note")
router.register("leaky-notes", LeakyNoteViewSet, basename="leaky-note")
router.register("leaky-note-texts", LeakyNoteTextViewSet, basename="leaky-note-text")
router.register("notes-by-text", NoteByTextViewSet, basename="note-by-text")
router.register("notes-form-first", NoteFormFirstViewSet, basename="note-form-first")
router.register("note-makers", NoteMakerViewSet, basename="note-maker")
router.register("notes-in-bulk", NoteBulkViewSet, basename="note-bulk")
router.register("note-reports", NoteReportViewSet, basename="note-report")
router.register("closed-notes", ClosedNoteViewSet, basename="closed-note")
router.register("endless-notes", EndlessNoteViewSet, basename="endless-note")
router.register("diary", NoteDiaryViewSet, basename="diary")
# Two that open only some of their table's notes (CAT-8): guarded and leaky.
router.register("shown-notes", ShownNoteViewSet, basename="shown-note")
router.register("leaky-shown-notes", LeakyShownNoteViewSet, basename="leaky-shown-note")

# Two apps whose routers happen to pick one name. config/urls.py mounts each app with no namespace, so their
# names meet. The leaky one comes first: Django finds a name's last route, so a sweep that went by names
# alone would only ever call the guarded one.
leaky_twin = SimpleRouter()
leaky_twin.register("twin-notes-leaky", LeakyNoteViewSet, basename="twin-note")
twin = SimpleRouter()
twin.register("twin-notes", NoteViewSet, basename="twin-note")

urlpatterns = [
    path("api/v1/probe/", include(router.urls)),
    path("api/v1/probe/", include(leaky_twin.urls)),
    path("api/v1/probe/", include(twin.urls)),
    # A list nested under another row, and a route with no name: the sweep can build neither address.
    path("api/v1/probe/owners/<uuid:owner>/notes/", NoteViewSet.as_view({"get": "list"}), name="nested-note-list"),
    path("api/v1/probe/unnamed-notes/", NoteViewSet.as_view({"get": "list"})),
    path("api/v1/probe/count/", note_count, name="note-count"),
    # The same plain view, mounted the older way, with a regular expression that starts with ^.
    re_path(r"^api/v1/probe/raw-count/$", note_count, name="raw-note-count"),
    # Device routes, for the sweep's device check (AUTH-2): built the usual way, leaky, and blind.
    path("api/devices/v1/probe/shop/", DeviceShopView.as_view(), name="probe-device-shop"),
    path("api/devices/v1/probe/leaky/", LeakyDeviceView.as_view(), name="probe-device-leaky"),
    path("api/devices/v1/probe/blind/", BlindDeviceView.as_view(), name="probe-device-blind"),
    path("api/devices/v1/probe/leaky-open/", LeakyOpenDeviceView.as_view(), name="probe-device-leaky-open"),
    path("api/devices/v1/probe/maker/", DeviceMakerView.as_view(), name="probe-device-maker"),
    path(
        "api/devices/v1/probe/leaky-set/",
        LeakyDeviceViewSet.as_view({"get": "list"}),
        name="probe-device-leaky-set",
    ),
    # Device routes whose address names one note, for the sweep's row check (CTRL-3): guarded, leaky, PUT alone, and
    # one whose address takes a part that is no row's id, which the sweep can't fill.
    path("api/devices/v1/probe/notes/<uuid:pk>/", DeviceNoteView.as_view(), name="probe-device-note"),
    path("api/devices/v1/probe/leaky-notes/<uuid:pk>/", LeakyDeviceNoteView.as_view(), name="probe-device-leaky-note"),
    path("api/devices/v1/probe/note-files/<uuid:pk>/", DeviceNoteFileView.as_view(), name="probe-device-note-file"),
    # Two that show only some of their table's notes (CAT-8): guarded and leaky.
    path("api/devices/v1/probe/shown-notes/<uuid:pk>/", DeviceShownNoteView.as_view(), name="probe-device-shown-note"),
    path(
        "api/devices/v1/probe/leaky-shown-notes/<uuid:pk>/",
        LeakyDeviceShownNoteView.as_view(),
        name="probe-device-leaky-shown-note",
    ),
    path(
        "api/devices/v1/probe/owners/<uuid:owner>/notes/",
        DeviceShopView.as_view(),
        name="probe-device-nested",
    ),
]
