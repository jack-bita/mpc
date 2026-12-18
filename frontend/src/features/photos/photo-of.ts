// photo-of.ts — what a page tells the shared Picha card and its two sheets about the one photo it keeps (CAT-8): whose
// photo it is, where it opens, the page's own server calls, and the codes the server answers them with. A worker's page
// fills it in for a face (worker-photo.tsx, PPL-9), a product's page for its photo (CAT-8): the card, the sheets, their
// order of things and their refusals are one, so a fix to one reaches both, never copied (CAT-8's card).
//
// Generic in the server's answer, `T`: a worker for one, a product's page for the other. The card reads only what it
// is told here, never a field of `T` of its own.

import type { Limits } from "@/lib/shrink-photo";

/** Whose photo it is, and how the page saves, takes off and opens it. */
export type PhotoOf<T> = {
  /** The name the words say: "Picha ya Asha", "Picha ya Pumba ya mahindi". */
  name: string;
  /** The photo shown now, by its id; none, null. */
  photo: string | null;
  /** Where an <img> opens a photo, by its id: through the route that asks who may (a worker's, photo-address.ts; a
   * product's, its own route, productPhotoAddress in products.ts). */
  address: (photo: string) => string;
  /** Hifadhi: the photo's bytes, its id made on the phone, and the photo it replaces, as it was on the screen. */
  save: (photo: Blob, id: string, insteadOf: string | null) => Promise<T>;
  /** Ondoa picha: the photo it takes off, as it was on the screen, and why. */
  remove: (photo: string, reason: string) => Promise<T>;
  /** The photo the server's answer shows: the sheet says "saved" only beside its own. */
  photoOf: (answer: T) => string | null;
  /** The name the server's answer gives, for the line after a change. */
  nameOf: (answer: T) => string;
  /** The server's answer, kept where the page and its list read it, which are then asked again. */
  keep: (answer: T) => void;
  /** Asked again: after Ghairi, as a change whose answer was lost may have been made, and after a refusal that closes
   * the sheet. */
  refresh: () => void;
  /** The page's codes, beside version_conflict, that say someone else changed it first, so the sheet closes and the
   * card says it: a worker marked as left (staff.left). */
  changedMeanwhile: ReadonlySet<string>;
  /** The page's code for an empty reason, shown beside Sababu (staff.reason_required, product.reason_required). */
  reasonRequired: string;
  /** The page's code whose sentence says the demo keeps no photo a visitor picks. */
  demoCode: string;
  /** How small the phone makes the photo before it is shown or sent: a face's size unless told (shrink-photo.ts), a
   * product's smaller (PRODUCT_PHOTO, CAT-8). */
  shrink?: Limits;
};

/** Whether a refusal says someone else changed it first: the sheet closes, the card says it, the page is read again. */
export function closesTheSheet<T>(
  of: PhotoOf<T>,
  code: string | undefined,
): code is string {
  return (
    code !== undefined &&
    (code === "version_conflict" || of.changedMeanwhile.has(code))
  );
}
