import { BrowserCodeReader } from "@zxing/browser";
import {
  QRCodeReader,
  DecodeHintType,
  type BinaryBitmap,
  type Result,
} from "@zxing/library";

/** Normal camera detection plus a fallback for clean, axis-aligned printed codes. */
export function decodeRecoveryBitmap(bitmap: BinaryBitmap): Result {
  const reader = new QRCodeReader();
  try {
    return reader.decode(bitmap, new Map([[DecodeHintType.TRY_HARDER, true]]));
  } catch (normalError) {
    try {
      return reader.decode(
        bitmap,
        new Map([[DecodeHintType.PURE_BARCODE, true]]),
      );
    } catch {
      throw normalError;
    }
  } finally {
    reader.reset();
  }
}
export function recoveryReader() {
  return new BrowserCodeReader({
    decode: (bitmap) => decodeRecoveryBitmap(bitmap),
    reset: () => {},
  });
}
