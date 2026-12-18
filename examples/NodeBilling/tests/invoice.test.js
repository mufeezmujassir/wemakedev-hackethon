import test from "node:test";
import assert from "node:assert/strict";
import { calculateTotal } from "../src/invoice.js";

test("invoice totals use the historical line price", () => {
  assert.equal(calculateTotal([{ quantity: 2, unitPrice: 10, currentPrice: 12 }]), 20);
});
