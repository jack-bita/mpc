// remove-photo-sheet.tsx — Ondoa picha (PPL-9's, shared at CAT-8): take a photo off, with a reason, through the page's
// own POST …/remove-photo/ (`remove`, photo-of.ts). Opens from the card's own Ondoa picha (photo-card.tsx), in a sheet
// over the page (sheet.tsx), titled "Ondoa picha ya Asha"; then Sababu, Ghairi and Ondoa picha, red, as Jack drew it:
// the photo's file goes for good. Its row stays on the server, with who, when and this reason (rule 7).
//
// It names the photo it takes off, the one that was on the screen as the button was tapped, kept for as long as the
// sheet is open whatever the page reads meanwhile: a newer one set in between, which nobody here saw, is refused by the
// server (409 version_conflict) and stays. The sheet then closes, the card says the photo changed, and the page is read
// again, so the card shows the one there now. A photo already gone is done: the server answers with the page as it is,
// so a tap sent again after an answer the network lost says the same line.
//
// Sababu is required. Empty, or spaces alone, is said at once, beside its box, in the server's own sentence, and
// nothing is sent; the server's own reason code (`reasonRequired`) comes as the whole request's code, and shows beside
// the box all the same (end-form.tsx). The page's codes that say someone else changed it first (`changedMeanwhile`, a
// worker who left) close the sheet, say it, and read the page again. Every other refusal shows above the sheet's
// buttons, the reason kept: who may, and on the demo its own code.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslations } from "use-intl";

import { useApiErrorWords } from "@/api/errors";
import { aboutTheChange, ApiRefusal } from "@/api/refusal";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { Field } from "@/components/design/field";
import { Sheet } from "@/components/design/sheet";
import { codeMessage, useCodeWords } from "@/i18n/codes";
import { useOnline } from "@/offline/network";

import { closesTheSheet, type PhotoOf } from "./photo-of";

export function RemovePhotoSheet<T>({
  of,
  photo,
  onDone,
  onChangedMeanwhile,
  onCancel,
  finalFocus,
}: {
  /** Whose photo, and the page's own calls and codes (photo-of.ts). */
  of: PhotoOf<T>;
  /** The photo that was on the screen as the button was tapped, by its id. */
  photo: string;
  /** Taken off: the server's answer. */
  onDone: (answer: T) => void;
  /** Someone else changed it first: what to say on the card. */
  onChangedMeanwhile: (sentence: string) => void;
  /** Ghairi or Esc. */
  onCancel: () => void;
  /** Where the keyboard goes as the sheet goes (sheet.tsx). */
  finalFocus: () => HTMLElement | null;
}) {
  const t = useTranslations("photos");
  const codes = useCodeWords();
  const { fieldMessages } = useApiErrorWords();
  const online = useOnline();
  const [reason, setReason] = useState("");
  const [own, setOwn] = useState<string | undefined>(undefined);

  const remove = useMutation({
    mutationFn: (why: string) => of.remove(photo, why),
    onSuccess: (changed) => {
      // As it is now, on its page and in its list at once, then both asked again.
      of.keep(changed);
      onDone(changed);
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

  /** The sheet's Ondoa picha, or Enter in its box: the sheet's own form stops the browser's send (sheet.tsx). */
  function send() {
    // The last send's refusal is about what was sent then: each tap shows only what it finds (setting-form.tsx).
    remove.reset();
    // Spaces alone are no reason, as the server says too.
    const why = reason.trim();
    const check = why === "" ? of.reasonRequired : undefined;
    setOwn(check);
    if (check !== undefined) return;
    remove.mutate(why);
  }

  // Where each refusal shows: beside Sababu, the form's own first, then the server's, by its code or its field. The
  // codes that close the sheet show nothing here; everything else is ApiErrorAlert's, above the sheet's buttons.
  const code =
    remove.error instanceof ApiRefusal ? remove.error.body.code : undefined;
  const besideBox = code === of.reasonRequired;
  const above =
    closesTheSheet(of, code) || besideBox
      ? null
      : aboutTheChange(remove.error, ["reason"]);

  return (
    <Sheet
      open
      onClose={onCancel}
      title={t("removeTitle", { name: of.name })}
      actionLabel={t("remove")}
      // Danger, as Ameondoka: the photo's file goes for good.
      actionKind="danger"
      onAction={send}
      // Held while it is sent, so a second tap sends nothing, and the sheet stays until its answer comes.
      busy={remove.isPending}
      // Offline, nothing is sent, so nothing waits unsent while it looks done (setting-form.tsx).
      actionDisabled={!online}
      finalFocus={finalFocus}
    >
      <Field
        label={t("reason")}
        hint={t("reasonHint")}
        error={
          (own === undefined ? undefined : codeMessage(codes, own)) ??
          (besideBox ? codeMessage(codes, of.reasonRequired) : undefined) ??
          fieldMessages(remove.error).reason
        }
        value={reason}
        onChange={(event) => setReason(event.target.value)}
        autoComplete="off"
        // As the photo's row keeps it (a reason's 500 characters, on the server's both routes).
        maxLength={500}
        // The person just asked for this sheet: the keyboard starts in its box.
        autoFocus
      />
      {/* Who may, the demo's code, no network, the server's own problem. */}
      <ApiErrorAlert error={above} />
    </Sheet>
  );
}
