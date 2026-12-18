// photo-sheet.tsx — a new photo, shown before it is saved, for any page that keeps one (PPL-9's, shared at CAT-8): a
// worker's face on their page, a product's photo on its own. The photo the phone handed over, read and shrunk here, on
// the phone (shrink-photo.ts, as a phone's own photo is 3 to 5 MB, and the server keeps none over 1 MB), in a sheet
// over the page (sheet.tsx), titled "Picha ya Asha" or "Picha ya Pumba ya mahindi", with Ghairi and Hifadhi.
//
// What shows is what goes: the small copy, never the phone's own file, whose hidden data (where it was taken, when) the
// copy doesn't hold. Nothing is sent until Hifadhi: then the copy's bytes, as the request's whole body, with no form
// around them, through the page's own PUT …/photo/ (`save`, photo-card.tsx; the server's check is by the bytes,
// apps/control/services.py).
//
// The photo's id is made here as the sheet opens, once (ADR-0007): Hifadhi tapped again, after an answer the network
// lost, sends the same photo under the same id, and the server answers with the worker or the product as it is now:
// saved, when it shows this photo; else someone changed it since, and the card says that instead. A photo picked again
// is another sheet, so another photo.
//
// A photo this browser can't read, as some can't an iPhone's HEIC, is said at once, and Hifadhi stays off.
//
// On the demo (Jack, PPL-9 and CAT-8) the photo shows and Hifadhi is off, with the page's own code's sentence: every
// visitor there is Meneja, so one kept would show to every visitor after, maybe a real person's face. The server
// refuses one too, for a page that doesn't know yet that it is the demo's.
//
// It names the photo it replaces, the one that was on the screen as it was picked, or none: another one shows by now,
// which nobody here saw, and the server refuses (409 version_conflict), as a replaced photo's file is gone for good
// (Jack, PPL-9's review: A). Then, and at the page's own codes that say the same (a worker who left,
// `changedMeanwhile`), the sheet closes, the card says it, and the page is read again, so the card shows the photo
// there now. Every other refusal shows above the sheet's buttons, the photo still there to try again: who may, the
// demo's, the file's own (attachment.*), the id's.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useMutation } from "@tanstack/react-query";
import Image from "next/image";
import { useEffect, useState } from "react";
import { useTranslations } from "use-intl";

import { aboutTheChange, ApiRefusal } from "@/api/refusal";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { Alert, AlertDescription } from "@/components/design/alert";
import { Sheet } from "@/components/design/sheet";
import { codeMessage, useCodeWords } from "@/i18n/codes";
import { newId } from "@/lib/ids";
import { shrinkFile } from "@/lib/shrink-photo";
import { useOnline } from "@/offline/network";

import { closesTheSheet, type PhotoOf } from "./photo-of";

/** The photo as the sheet has it: still being read; the small copy, with the address an <img> shows it at; or none, as
 * this browser can't read it. */
type Shot = "reading" | { photo: Blob; address: string } | "unreadable";

export function PhotoSheet<T>({
  of,
  file,
  insteadOf,
  demo,
  onDone,
  onChangedMeanwhile,
  onCancel,
  finalFocus,
}: {
  /** Whose photo, and the page's own calls and codes (photo-of.ts). */
  of: PhotoOf<T>;
  /** What the phone's camera or gallery handed over. */
  file: File;
  /** The photo that was on the screen as this one was picked, by its id; none, null. */
  insteadOf: string | null;
  /** This is the demo, where no photo a visitor picks is kept. */
  demo: boolean;
  /** Saved: the server's answer. */
  onDone: (answer: T) => void;
  /** Someone else changed it first: what to say on the card. */
  onChangedMeanwhile: (sentence: string) => void;
  /** Ghairi or Esc. */
  onCancel: () => void;
  /** Where the keyboard goes as the sheet goes (sheet.tsx). */
  finalFocus: () => HTMLElement | null;
}) {
  const t = useTranslations("photos");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const codes = useCodeWords();
  const online = useOnline();
  const [id] = useState(newId);
  const [shot, setShot] = useState<Shot>("reading");

  useEffect(() => {
    // Closed, or another photo picked, before this one was read: what comes then is no one's.
    let gone = false;
    let address: string | null = null;
    // A face's size unless the page says another (a product's, CAT-8).
    (of.shrink === undefined
      ? shrinkFile(file)
      : shrinkFile(file, of.shrink)
    ).then(
      (photo) => {
        if (gone) return;
        address = URL.createObjectURL(photo);
        setShot({ photo, address });
      },
      (error: unknown) => {
        // The browser's own words, for whoever looks: the screen says it in the person's.
        console.error("the chosen photo was not read", error);
        if (!gone) setShot("unreadable");
      },
    );
    return () => {
      gone = true;
      // The copy's bytes live in the browser's memory at that address until it is freed.
      if (address !== null) URL.revokeObjectURL(address);
    };
  }, [file, of.shrink]);

  const save = useMutation({
    mutationFn: (photo: Blob) => of.save(photo, id, insteadOf),
    // Nothing of the photo outlives the sheet in the store, which everyone on this phone shares (UI-4): a face above
    // all.
    gcTime: 0,
    onSuccess: (changed) => {
      // As it is now, on its page and in its list at once, then both asked again.
      of.keep(changed);
      // The server answers a photo sent again with the page as it is now, whatever it shows by now: kept the first
      // time, its answer lost, and changed or taken off by someone else since. "Saved" would then stand beside another
      // photo, or beside Hakuna picha (PPL-9's review).
      if (of.photoOf(changed) === id) onDone(changed);
      else
        onChangedMeanwhile(t("changedMeanwhile", { name: of.nameOf(changed) }));
    },
    onError: (error) => {
      const code = error instanceof ApiRefusal ? error.body.code : undefined;
      if (!closesTheSheet(of, code)) return;
      of.refresh();
      onChangedMeanwhile(
        code === "version_conflict"
          ? // Said of the photo, as the code's own sentence says only that something changed.
            t("changedMeanwhile", { name: of.name })
          : codeMessage(codes, code),
      );
    },
  });

  const ready = typeof shot === "object";
  const code =
    save.error instanceof ApiRefusal ? save.error.body.code : undefined;
  // A refusal that closes the sheet shows nothing here. A field's, as id.taken comes on `id`, has no box to sit beside,
  // so it shows above too, never nowhere (aboutTheChange).
  const above = closesTheSheet(of, code) ? null : aboutTheChange(save.error);

  /** Hifadhi, or Enter: the sheet calls it only while Hifadhi is on (sheet.tsx). */
  function send() {
    if (ready) save.mutate(shot.photo);
  }

  return (
    <Sheet
      open
      onClose={onCancel}
      title={t("sheetTitle", { name: of.name })}
      actionLabel={t("save")}
      onAction={send}
      // Held while it is sent, so a second tap sends nothing, and the sheet stays until its answer comes.
      busy={save.isPending}
      // Off until there is a photo; on the demo, with the line saying why; and offline, so nothing waits unsent while
      // it looks done (setting-form.tsx).
      actionDisabled={!ready || demo || !online}
      finalFocus={finalFocus}
    >
      <p role="status" className={shot === "reading" ? "text-lg" : "sr-only"}>
        {shot === "reading" ? loginWords("waiting") : null}
      </p>
      {ready ? (
        <Image
          unoptimized
          src={shot.address}
          alt={t("newAlt", { name: of.name })}
          width={1200}
          height={1600}
          className="mx-auto h-auto w-56 rounded-lg"
        />
      ) : null}
      {shot === "unreadable" ? (
        <Alert kind="danger">
          <AlertDescription>{t("unreadable")}</AlertDescription>
        </Alert>
      ) : null}
      {demo ? <p>{codeMessage(codes, of.demoCode)}</p> : null}
      <ApiErrorAlert error={above} />
    </Sheet>
  );
}
