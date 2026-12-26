// arrange-sheet.tsx — Panga: the order of Mzigo's list and how many products it shows at a time, in a sheet over it, as
// Jack asked (STK-10, 24 Dec 2026):
//
//   ┌──────────────────────────────────┐
//   │ Panga                            │
//   │ Mpangilio                        │
//   │ (•) A hadi Z                     │
//   │ ( ) Z hadi A                     │
//   │ Onyesha                          │
//   │ ( ) 10  (•) 20  ( ) 50  ( ) 100  │
//   │ [ Ghairi ]           [ Onyesha ] │
//   └──────────────────────────────────┘
//
// A shop with hundreds of products wants a short page on a phone and a long one on a laptop. The screen keeps both
// choices, in its address, and this sheet only picks them: Ghairi leaves the list as it was.
//
// "use client": it asks use-intl for words (use-client.test.ts), and keeps what is picked.
"use client";

import { useState } from "react";
import { useTranslations } from "use-intl";

import { Choice } from "@/components/design/choice";
import { Sheet } from "@/components/design/sheet";

import {
  type Arrangement,
  NAME_ORDERS,
  orderFrom,
  PAGE_SIZES,
  sizeFrom,
} from "./stock";

export function ArrangeSheet({
  now,
  onShow,
  onClose,
  finalFocus,
}: {
  /** How the list stands now, picked as the sheet opens. */
  now: Arrangement;
  /** Onyesha: the list arranged like this. */
  onShow: (next: Arrangement) => void;
  onClose: () => void;
  /** Where the keyboard goes as it closes: Panga's button. Named, never left to Base UI's guess (UI-10's review). */
  finalFocus: () => HTMLElement | null;
}) {
  const t = useTranslations("stockPage.arrange");
  const [order, setOrder] = useState<string>(now.order);
  const [size, setSize] = useState(String(now.size));
  return (
    <Sheet
      open
      onClose={onClose}
      title={t("title")}
      actionLabel={t("show")}
      finalFocus={finalFocus}
      onAction={() => onShow({ order: orderFrom(order), size: sizeFrom(size) })}
    >
      <Choice
        label={t("order")}
        options={NAME_ORDERS.map((each) => ({
          value: each,
          label: t(`orders.${each}`),
        }))}
        value={order}
        onValueChange={setOrder}
      />
      <Choice
        label={t("size")}
        options={PAGE_SIZES.map((each) => ({
          value: String(each),
          label: String(each),
        }))}
        value={size}
        onValueChange={setSize}
      />
    </Sheet>
  );
}
