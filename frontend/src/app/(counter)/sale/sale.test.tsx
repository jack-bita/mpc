// sale.test.tsx — the Uza screen (SALE-3): who may use it, its way back, and nothing asked of the server. The
// search, the lines and the cash have tests of their own beside this one. Fake people: the rows are made up.
import { fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveDevice } from "@/features/devices/this-device";
import { arriveAtCounter } from "@/features/login/at-the-counter";
import { SELLING_KEYS } from "@/features/sales/may-sell";
import { DAWA, DAWA_LAPTOP, VYAKULA } from "@/test/devices";
import { staffRow, theLaptopKnows } from "@/test/laptop";
import { render } from "@/test/render";
import { router } from "@/test/router";

import CounterLayout from "../layout";
import SalePage from "./page";

/** Asha sells on Dawa: both keys there. */
const ASHA = {
  ...staffRow("019a5e00-0000-7000-8000-0000000000c2", "Asha Mfano", "Asha"),
  permissions: {
    every_side: [],
    sides: [{ side: DAWA.id, permissions: [...SELLING_KEYS] }],
  },
};
/** Juma sells on Vyakula only: no key on the Dawa laptop's side. */
const JUMA = {
  ...staffRow("019a5e00-0000-7000-8000-0000000000c3", "Juma Mfano", "Juma"),
  permissions: {
    every_side: [],
    sides: [{ side: VYAKULA.id, permissions: [...SELLING_KEYS] }],
  },
};

const NOT_ALLOWED =
  "Huna ruhusa ya kuuza kwenye upande huu. Mwenye duka anaweza kukupa ruhusa hiyo.";

/** The screen, inside the counter's frame, with `who` logged in at the home page before it opened. */
async function theScreen(who: typeof ASHA) {
  arriveAtCounter(who, 15, "server");
  render(
    <CounterLayout>
      <SalePage />
    </CounterLayout>,
  );
  await screen.findByRole("heading", { level: 1, name: "Uza" });
}

beforeEach(async () => {
  // The Dawa laptop, registered, with both people on its copy of the staff.
  saveDevice(DAWA_LAPTOP);
  await theLaptopKnows(ASHA, JUMA);
});
afterEach(() => {
  vi.restoreAllMocks();
});

describe("who may sell", () => {
  it("opens for a seller with both keys on this laptop's side, and asks the server nothing", async () => {
    // A counter screen reads the laptop alone, so it is the same with the internet down (rule 5).
    const fetch = vi.spyOn(globalThis, "fetch");
    await theScreen(ASHA);

    expect(screen.queryByText(NOT_ALLOWED)).toBeNull();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("says why to someone who typed its address without the keys here", async () => {
    // Juma's keys are on Vyakula; this laptop is Dawa's. The welcome never offered him Uza.
    await theScreen(JUMA);

    expect(await screen.findByText(NOT_ALLOWED)).toBeDefined();
  });
});

describe("the way back", () => {
  it("is the back arrow, to the welcome, and no Rudi", async () => {
    // Every page reached from another has the arrow at its top left, the one way back (Jack, OPS-13).
    await theScreen(ASHA);

    expect(screen.queryByRole("link", { name: "Rudi" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Rudi ulipotoka" }));
    expect(router.push).toHaveBeenCalledWith("/");
  });
});
