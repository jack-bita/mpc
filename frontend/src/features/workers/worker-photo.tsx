// worker-photo.tsx — Picha, a worker's photo on their own page (PPL-9): the shared card (photo-card.tsx, CAT-8), told
// whose face it is and how a worker's routes save, take off and open it. The card, its two sheets, their order of
// things and their refusals are the photos' own, one for a worker and a product alike; what is a worker's is here.
//
// The first card of the page, as the face says whose page it is. The photo shows for every worker, one who left
// included, as the job keeps what it was; the buttons as Kuingia's do: for a worker working or suspended, none for one
// who left, none on one's own page, where Taarifa zake's line already says why (staff.own). Who may is the rule for a
// worker's details (02 §5), and the server's to ask.
//
// The face opens from the photos' own route (CTRL-3), never kept by the browser (no-store), so a photo behind a key
// taken away stops opening. Nothing of the face outlives the sheet in the store (photo-sheet.tsx).
//
// On the demo (Jack, PPL-9) the sheet shows the photo, and saves nothing: demo.photos_fixed says why. A worker marked
// as left meanwhile (staff.left) closes the sheet, as a photo changed meanwhile does.
//
// "use client": it asks the store, and hands the card a worker's own calls.
"use client";

import { type QueryClient, useQueryClient } from "@tanstack/react-query";

import { api } from "@/api/client";
import { answerOf } from "@/api/refusal";
import type { WhoIsHere } from "@/features/people/who-is-here";
import { PhotoCard } from "@/features/photos/photo-card";
import type { PhotoOf } from "@/features/photos/photo-of";
import { photoAddress } from "@/lib/photo-address";

import { keepWorker, type Worker, WORKERS } from "./workers";

/** A worker marked as left meanwhile closes the sheet, beside a photo changed meanwhile. */
const CHANGED_MEANWHILE: ReadonlySet<string> = new Set(["staff.left"]);

/** A worker's face, as the shared card and its sheets need it (photo-of.ts). */
function faceOf(worker: Worker, store: QueryClient): PhotoOf<Worker> {
  return {
    name: worker.display_name,
    photo: worker.photo,
    address: photoAddress,
    save: async (photo, id, insteadOf) =>
      answerOf(
        api.PUT("/api/v1/people/staff/{id}/photo/", {
          params: {
            path: { id: worker.id },
            // None is said by leaving it out.
            query: { photo: id, instead_of: insteadOf ?? undefined },
          },
          // The photo's bytes alone, past the client's JSON, as the laptop's photos go (offline/sync/attachments.ts):
          // the server's description names the body a string, as OpenAPI writes any file. fetch gives an ArrayBuffer
          // its length, so the route never has to answer 411 for want of one.
          body: (await photo.arrayBuffer()) as unknown as string,
          bodySerializer: (body) => body,
          headers: { "Content-Type": photo.type },
        }),
      ),
    remove: (photo, reason) =>
      answerOf(
        api.POST("/api/v1/people/staff/{id}/remove-photo/", {
          params: { path: { id: worker.id } },
          body: { photo, reason },
        }),
      ),
    photoOf: (changed) => changed.photo,
    nameOf: (changed) => changed.display_name,
    keep: (changed) => {
      // The worker as they are now, on their page and in the list at once, then both asked again (workers.ts).
      keepWorker(store, changed);
      void store.invalidateQueries({ queryKey: WORKERS });
    },
    refresh: () => void store.invalidateQueries({ queryKey: WORKERS }),
    changedMeanwhile: CHANGED_MEANWHILE,
    reasonRequired: "staff.reason_required",
    demoCode: "demo.photos_fixed",
  };
}

export function WorkerPhoto({
  worker,
  me,
  demo = false,
}: {
  worker: Worker;
  me: WhoIsHere;
  /** This is the demo, where no worker's photo is kept. */
  demo?: boolean;
}) {
  const store = useQueryClient();
  // Who may see the buttons (see the top); they stay under an open sheet, so Ghairi gives the keyboard back to the very
  // button that was tapped.
  const showButtons = worker.status !== "left" && worker.id !== me.staff.id;
  return (
    <PhotoCard
      of={faceOf(worker, store)}
      showButtons={showButtons}
      demo={demo}
    />
  );
}
