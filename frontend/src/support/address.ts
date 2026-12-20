// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.

/**
 * The owner's public Solana receiving address, the same one the Support panel
 * of Crazy Battle (battle.sumitsuman.com) shows. Copied verbatim; never
 * generated or derived. A test pins its exact value and checks that it decodes
 * to a 32-byte Solana public key, so an accidental edit fails the build.
 */
export const SUPPORT_ADDRESS = "DAYAXFizQ7qGLawez3NfKedaHQ8wSvQPwEzpyxWgv7BE";
export const SUPPORT_NETWORK = "Solana (SOL)";

const BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

/** Base58 (Bitcoin alphabet) to bytes; null for characters outside the alphabet. */
export function base58Decode(text: string): Uint8Array | null {
  let value = 0n;
  for (const char of text) {
    const digit = BASE58.indexOf(char);
    if (digit < 0) return null;
    value = value * 58n + BigInt(digit);
  }
  const bytes: number[] = [];
  while (value > 0n) {
    bytes.unshift(Number(value % 256n));
    value /= 256n;
  }
  for (const char of text) {
    if (char !== "1") break;
    bytes.unshift(0);
  }
  return Uint8Array.from(bytes);
}
