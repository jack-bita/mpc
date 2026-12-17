// shrink-photo.test.ts — a photo is made small on the laptop before it is kept (ATT-3, 03 §5.13): its
// longest side at most 1,600 px, its shape kept, and the first JPEG quality that comes to about 150 KB; a product's
// photo, 800 px and about 60 KB (CAT-8).
//
// The tests' browser (jsdom) has no canvas, so these test the two decisions, the size and the quality,
// with a pretend encoder. The drawing itself is proven in real Chromium, by the browser test of the
// clock-in photo (e2e/clock-in-photo.spec.ts).
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  AIM,
  fitWithin,
  LONGEST_SIDE,
  PRODUCT_PHOTO,
  QUALITIES,
  shrinkFile,
  shrinkFrame,
  smallEnough,
} from "./shrink-photo";

describe("fitWithin", () => {
  it("brings a wide camera frame down to 1,600 px, keeping its shape", () => {
    // A laptop's full-HD webcam.
    expect(fitWithin(1920, 1080)).toEqual({ width: 1600, height: 900 });
  });

  it("brings a tall phone photo down by its height", () => {
    // The shop's own registered phone, held upright; a phone's 4000 × 3000 photo too.
    expect(fitWithin(1080, 1920)).toEqual({ width: 900, height: 1600 });
    expect(fitWithin(3000, 4000)).toEqual({ width: 1200, height: 1600 });
  });

  it("leaves a frame already small enough as it is", () => {
    // Most laptop webcams give 1280 × 720: nothing to shrink, only the quality to choose.
    expect(fitWithin(1280, 720)).toEqual({ width: 1280, height: 720 });
    expect(fitWithin(LONGEST_SIDE, 1200)).toEqual({
      width: 1600,
      height: 1200,
    });
  });

  it("never rounds a thin side down to nothing", () => {
    expect(fitWithin(10_000, 3)).toEqual({ width: 1600, height: 1 });
  });

  it("brings a product's photo down to 800 px, the longest side it is told (CAT-8)", () => {
    expect(PRODUCT_PHOTO.longest).toBe(800);
    expect(fitWithin(4000, 3000, PRODUCT_PHOTO.longest)).toEqual({
      width: 800,
      height: 600,
    });
    expect(fitWithin(640, 480, PRODUCT_PHOTO.longest)).toEqual({
      width: 640,
      height: 480,
    });
  });
});

/** A pretend encoder: the size each quality gives, and the qualities it was asked for, in order. */
function encoder(sizes: Record<number, number>) {
  const asked: number[] = [];
  const encode = (quality: number) => {
    asked.push(quality);
    return Promise.resolve(
      new Blob([new Uint8Array(sizes[quality] ?? 0)], { type: "image/jpeg" }),
    );
  };
  return { encode, asked };
}

describe("smallEnough", () => {
  it("keeps the first quality that comes to about 150 KB, and tries no lower", async () => {
    // A busy picture: the best two qualities are too big, the third fits.
    const { encode, asked } = encoder({
      0.85: 400_000,
      0.75: 260_000,
      0.65: 140_000,
      0.55: 100_000,
    });

    expect((await smallEnough(encode)).size).toBe(140_000);
    expect(asked).toEqual([0.85, 0.75, 0.65]);
  });

  it("keeps the best quality when it already fits", async () => {
    // A plain wall behind the worker: small at once, so the face stays as sharp as it can be.
    const { encode, asked } = encoder({ 0.85: 90_000 });

    expect((await smallEnough(encode)).size).toBe(90_000);
    expect(asked).toEqual([0.85]);
  });

  it("keeps the smallest when none fits", async () => {
    // Every quality over the aim: the smallest is still kept, and labelPhoto refuses it only over 1 MB.
    const sizes = Object.fromEntries(
      QUALITIES.map((quality, place) => [quality, AIM + 50_000 - place]),
    );
    const { encode, asked } = encoder(sizes);

    expect((await smallEnough(encode)).size).toBe(AIM + 50_000 - 4);
    expect(asked).toEqual([...QUALITIES]);
  });

  it("aims at about 60 KB for a product's photo, as it is told (CAT-8)", async () => {
    // 90 KB would do for a face; a product's photo goes one quality lower, as Bidhaa loads 50 of them on a bundle.
    expect(PRODUCT_PHOTO.aim).toBe(60 * 1024);
    const { encode, asked } = encoder({ 0.85: 90_000, 0.75: 55_000 });

    expect((await smallEnough(encode, PRODUCT_PHOTO.aim)).size).toBe(55_000);
    expect(asked).toEqual([0.85, 0.75]);
  });
});

describe("shrinkFrame", () => {
  it("refuses a frame with no picture in it yet", async () => {
    // A camera that has started but sent no frame reports a size of 0 × 0: nothing to draw, so the
    // clock-in goes on without a photo rather than with an empty one.
    await expect(shrinkFrame(new Image(), 0, 0)).rejects.toThrow();
  });
});

describe("shrinkFile", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  const PHOTO = new Blob([new Uint8Array([0xff, 0xd8, 0xff])], {
    type: "image/jpeg",
  });

  it("reads the photo with no option of its own, and lets go of its pixels even when it can't be drawn", async () => {
    // The tests' browser can read no photo: this one has no picture in it, which shrinkFrame refuses. The reading and
    // the drawing themselves are proven in real Chromium (e2e/workers.spec.ts).
    const close = vi.fn();
    const read = vi.fn(() => Promise.resolve({ width: 0, height: 0, close }));
    vi.stubGlobal("createImageBitmap", read);

    await expect(shrinkFile(PHOTO)).rejects.toThrow("no picture");

    // No option: a browser that doesn't know one by name throws at it, and no photo could be read there.
    expect(read).toHaveBeenCalledWith(PHOTO);
    expect(close).toHaveBeenCalledOnce();
  });

  /** A canvas that draws and saves, as jsdom's can't: what it was drawn at, and each quality's size, as told. */
  function aCanvas(sizes: Record<number, number>) {
    const drawImage = vi.fn();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
      drawImage,
    } as unknown as CanvasRenderingContext2D);
    vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation(
      (done, type, quality) =>
        done(
          new Blob([new Uint8Array(sizes[quality as number] ?? 0)], { type }),
        ),
    );
    return drawImage;
  }

  it("shrinks a face to 1,600 px and about 150 KB, unless told otherwise", async () => {
    const picture = { width: 4000, height: 3000, close: vi.fn() };
    vi.stubGlobal("createImageBitmap", () => Promise.resolve(picture));
    const drawImage = aCanvas({ 0.85: 90_000 });

    expect((await shrinkFile(PHOTO)).size).toBe(90_000);
    expect(drawImage).toHaveBeenCalledWith(picture, 0, 0, 1600, 1200);
    vi.restoreAllMocks();
  });

  it("shrinks a product's photo to 800 px and about 60 KB, as it is told (CAT-8)", async () => {
    const picture = { width: 4000, height: 3000, close: vi.fn() };
    vi.stubGlobal("createImageBitmap", () => Promise.resolve(picture));
    const drawImage = aCanvas({ 0.85: 90_000, 0.75: 55_000 });

    expect((await shrinkFile(PHOTO, PRODUCT_PHOTO)).size).toBe(55_000);
    expect(drawImage).toHaveBeenCalledWith(picture, 0, 0, 800, 600);
    expect(picture.close).toHaveBeenCalledOnce();
    vi.restoreAllMocks();
  });

  it("throws what the browser says of a file it can't read", async () => {
    vi.stubGlobal("createImageBitmap", () =>
      Promise.reject(new DOMException("not a picture", "InvalidStateError")),
    );

    await expect(shrinkFile(PHOTO)).rejects.toThrow("not a picture");
  });
});
