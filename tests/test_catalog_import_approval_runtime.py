from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_catalog_import_review_runtime_approval_cancel_and_retry():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for catalogue import approval runtime tests")

    html = (ROOT / "index.html").read_text(encoding="utf-8")
    start = html.index("const pendingCatalogImports={supplier:null,marketplace:null};")
    end = html.index("\nfunction catalogPriceHistoryChartHtml", start)
    workflow = html[start:end]

    script = r"""
const assert = require("node:assert/strict");

let language = "en";
const translations = {
  en: {
    catalogImportNew: "new",
    catalogImportPriceChanged: "price changed",
    catalogImportSamePrice: "same price",
    catalogImportUncompared: "uncompared"
  },
  ur: {
    catalogImportNew: "نئی",
    catalogImportPriceChanged: "قیمت بدلی",
    catalogImportSamePrice: "قیمت یک جیسی",
    catalogImportUncompared: "موازنہ دستیاب نہیں"
  }
};

const elements = new Map();
function $(id) {
  if (!elements.has(id)) elements.set(id, {innerHTML: "", textContent: ""});
  return elements.get(id);
}

let supplierCatalogRows = [{product_id: "old-supplier"}];
let marketCatalogRows = [{product_id: "old-market"}];

const stores = {
  supplier: {rows: [], reads: 0, writes: 0, failRead: false, failWrite: false},
  marketplace: {rows: [], reads: 0, writes: 0, failRead: false, failWrite: false}
};

async function storeOperation(kind, mode, action, rows) {
  const store = stores[kind];
  if (action === "all") {
    store.reads += 1;
    if (store.failRead) throw new Error("storage read failed");
    return store.rows.slice();
  }
  if (action === "put" && mode === "readwrite") {
    if (store.failWrite) throw new Error("storage write failed");
    if (store.blockWrite) {
      store.writeStarted?.();
      await new Promise(resolve => { store.releaseWrite = resolve; });
      store.blockWrite = false;
    }
    store.writes += 1;
    store.rows = rows.slice();
    return null;
  }
  throw new Error("Unexpected storage operation");
}
async function supplierCatalogStore(mode, action, rows) {
  return storeOperation("supplier", mode, action, rows);
}
async function marketplaceCatalogStore(mode, action, rows) {
  return storeOperation("marketplace", mode, action, rows);
}

function buildCatalogImportSnapshot(rows, existing, kind, savedAt) {
  const priceField = kind === "supplier" ? "product_cost" : "marketplace_price";
  const records = rows.map(row => ({
    ...row,
    record_id: [kind, row.country, row.product_id].join("::"),
    saved_at: savedAt,
    price_change_status: existing.some(item => item.product_id === row.product_id)
      ? "same_price"
      : "new"
  }));
  return {
    records,
    summary: {
      newCount: records.filter(row => row.price_change_status === "new").length,
      priceChangedCount: 0,
      samePriceCount: records.filter(row => row.price_change_status === "same_price").length,
      uncomparedCount: 0
    }
  };
}
function catalogImportSummaryText(summary, t) {
  return " · " + summary.newCount + " " + t.catalogImportNew;
}
function catalogPriceChangeLabel(row, priceField, t) {
  return row.price_change_status || t.catalogImportUncompared;
}
const supplierCatalogEscape = value => String(value ?? "")
  .replaceAll("&", "&amp;")
  .replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;")
  .replaceAll('"', "&quot;")
  .replaceAll("'", "&#39;");

async function saveSupplierCatalogSafely(rows, savedAt) {
  try {
    const existing = await supplierCatalogStore("readonly", "all");
    const snapshot = buildCatalogImportSnapshot(rows, existing, "supplier", savedAt);
    await supplierCatalogStore("readwrite", "put", snapshot.records);
    return {saved: true, summary: snapshot.summary};
  } catch (error) {
    return false;
  }
}
async function saveMarketplaceCatalogSafely(rows, savedAt, country, currency) {
  try {
    const normalized = rows.map(row => ({...row, country, currency}));
    const existing = await marketplaceCatalogStore("readonly", "all");
    const snapshot = buildCatalogImportSnapshot(normalized, existing, "marketplace", savedAt);
    await marketplaceCatalogStore("readwrite", "put", snapshot.records);
    return {saved: true, summary: snapshot.summary};
  } catch (error) {
    return false;
  }
}
async function renderSavedSupplierCatalog() {}
async function renderSavedMarketplaceCatalog() {}
"""

    script += workflow
    script += r"""
(async () => {
  const oldSupplierRows = supplierCatalogRows;
  const supplierRows = [{
    supplier_id: "zambeel",
    country: "PK",
    currency: "PKR",
    product_id: "S-100",
    title: "Test supplier product",
    product_cost: 125
  }];

  assert.equal(
    await queueCatalogImport(supplierRows, "supplier", "supplierReview", "supplierStatus"),
    true
  );
  assert.equal(stores.supplier.writes, 0, "preview must not write to storage");
  assert.equal(supplierCatalogRows, null, "unapproved rows must not enter matching");
  assert.match($("supplierReview").innerHTML, /Approve and save/);
  assert.equal(cancelCatalogImport("supplier"), true);
  assert.strictEqual(supplierCatalogRows, oldSupplierRows, "cancel must restore prior matching rows");
  assert.equal(stores.supplier.writes, 0);
  assert.equal(pendingCatalogImports.supplier, null);

  await queueCatalogImport(supplierRows, "supplier", "supplierReview", "supplierStatus");
  stores.supplier.failWrite = true;
  assert.equal(await approveCatalogImport("supplier"), false);
  assert.ok(pendingCatalogImports.supplier, "failed save must keep the review pending");
  assert.match($("supplierReview").innerHTML, /Approve and save/);
  assert.match($("supplierStatus").textContent, /Could not save/);
  assert.equal(stores.supplier.writes, 0);

  stores.supplier.failWrite = false;
  assert.equal(await approveCatalogImport("supplier"), true);
  assert.equal(stores.supplier.writes, 1);
  assert.deepEqual(supplierCatalogRows, supplierRows);
  assert.equal(pendingCatalogImports.supplier, null);
  assert.equal($("supplierReview").innerHTML, "");

  stores.supplier.failRead = true;
  await queueCatalogImport(supplierRows, "supplier", "supplierReview", "supplierStatus");
  assert.equal(pendingCatalogImports.supplier.storageReadable, false);
  assert.match($("supplierReview").innerHTML, /previous-price comparison is unavailable/);
  assert.equal(stores.supplier.writes, 1, "unreadable preview must not write");
  stores.supplier.failRead = false;
  assert.equal(await approveCatalogImport("supplier"), true, "approval should retry storage");
  assert.equal(stores.supplier.writes, 2);

  const concurrentRows = [{...supplierRows[0], product_id: "S-101"}];
  await queueCatalogImport(concurrentRows, "supplier", "supplierReview", "supplierStatus");
  stores.supplier.blockWrite = true;
  let signalWriteStarted;
  const writeStarted = new Promise(resolve => { signalWriteStarted = resolve; });
  stores.supplier.writeStarted = signalWriteStarted;
  const savingApproval = approveCatalogImport("supplier");
  await writeStarted;
  assert.equal(pendingCatalogImports.supplier.saving, true);
  const overlappingRows = [{...supplierRows[0], product_id: "S-102"}];
  assert.equal(
    await queueCatalogImport(overlappingRows, "supplier", "supplierReview", "supplierStatus"),
    false,
    "a new import must not replace a catalogue while approval is saving"
  );
  assert.equal(cancelCatalogImport("supplier"), false, "a saving catalogue cannot be cancelled");
  assert.equal(await approveCatalogImport("supplier"), false, "duplicate approval must be ignored");
  stores.supplier.releaseWrite();
  assert.equal(await savingApproval, true);
  assert.equal(pendingCatalogImports.supplier, null);
  assert.deepEqual(supplierCatalogRows, concurrentRows);
  assert.equal(stores.supplier.writes, 3);

  const marketplaceRows = [{
    source: "noon",
    country: "SA",
    currency: "SAR",
    product_id: "M-200",
    title: "Test marketplace product",
    marketplace_price: 90
  }];
  await queueCatalogImport(marketplaceRows, "marketplace", "marketplaceReview", "marketplaceStatus");
  assert.equal(stores.marketplace.writes, 0);
  assert.equal(await approveCatalogImport("marketplace"), true);
  assert.equal(stores.marketplace.writes, 1);
  assert.deepEqual(marketCatalogRows, marketplaceRows);
  assert.equal(pendingCatalogImports.marketplace, null);
})().catch(error => {
  process.stderr.write(String(error.stack || error));
  process.exitCode = 1;
});
"""
    result = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
