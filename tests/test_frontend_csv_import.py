from pathlib import Path


def test_supplier_and_marketplace_csv_importers_support_50_dynamic_rows():
    root = Path(__file__).resolve().parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")

    assert "function getNumberedSlotCount(prefix)" in html
    assert "function ensureNumberedSlots(prefix,requestedCount)" in html
    assert "Math.min(50,Math.max(3,requestedCount))" in html
    assert 'ensureNumberedSlots("supplierQuote",parsed.length)' in html
    assert 'ensureNumberedSlots("marketplace",parsed.length)' in html
    assert html.count("records.length>50") == 3
    assert 'getNumberedSlotCount("supplierQuote")' in html
    assert 'getNumberedSlotCount("marketplace")' in html
    assert "records.length>3" not in html
    assert "Up to 50 rows are imported" in html
    assert "زیادہ سے زیادہ 50" in html

def test_csv_parser_supports_quoted_commas_escaped_quotes_and_multiline_fields():
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for the inline CSV parser test")

    root = Path(__file__).resolve().parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    start = html.index("function parseSupplierQuoteCsv(source){")
    end = html.index('$(\"downloadMarketCsvTemplate\")', start)
    parser = html[start:end]
    sample = 'name,description\r\nWidget,"large, blue"\r\n"Quoted ""item""","line 1\nline 2"\r\n'
    expected = [["name", "description"], ["Widget", "large, blue"], ['Quoted "item"', "line 1\nline 2"]]
    malformed = [
        ('a,b\nbad"quote,x', "quote inside unquoted field"),
        ('a,b\n"quoted"x,y', "unexpected character after closing quote"),
        ('a,b\n"unterminated,x', "unclosed quoted field"),
    ]
    script = parser + "\nconst assert = require('node:assert/strict');\n"
    script += "assert.deepStrictEqual(parseSupplierQuoteCsv(" + repr(sample) + "), " + repr(expected) + ");\n"
    for value, message in malformed:
        script += "assert.throws(() => parseSupplierQuoteCsv(" + repr(value) + "), /" + message + "/);\n"
    result = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_csv_importers_report_record_numbers_and_reject_ambiguous_headers():
    root = Path(__file__).resolve().parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")

    assert html.count("CSV headers must be non-empty and unique") == 3
    assert 'required=["marketplace","price"]' in html
    assert 'allowed=["marketplace","price","shipping_cost","listing_url","observed_sold_count","captured_at"]' in html
    assert "CSV must include marketplace and price columns" in html
    assert "CSV contains unsupported columns:" in html
    assert html.count("column count does not match header") == 3
    assert 'CSV record "+recordNumber+":' in html
    assert "error.message" in html

def test_supplier_catalog_preview_survives_browser_storage_failure():
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for the supplier catalog storage helper test")

    root = Path(__file__).resolve().parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    start = html.index("function buildCatalogImportSnapshot(")
    end = html.index("\nconst supplierCatalogEscape", start)
    helper = html[start:end]
    handler_start = html.index('$("runSupplierCatalogImport").addEventListener')
    handler_end = html.index("\n});\nrenderSavedSupplierCatalog();", handler_start)
    handler = html[handler_start:handler_end]

    assert 'queueCatalogImport(rows,"supplier","supplierCatalogImportReview","supplierCatalogImportStatus")' in handler
    assert "saveSupplierCatalogSafely" not in handler
    assert 'box.innerHTML=result.row_errors' in handler

    script = """
let shouldFail = false;
let captured = null;
async function supplierCatalogStore(mode,action,rows) {
    if (shouldFail) throw new Error("storage quota exceeded");
    if (action === "all") return [];
    captured = {mode,action,rows};
}
const console = { warn: () => {} };
const assert = require("node:assert/strict");
""" + helper + """
(async () => {
    const rows = [{supplier_id:"zambeel",country:"PK",product_id:"BL-01",title:"Blender",product_cost:100}];
    const saved = await saveSupplierCatalogSafely(rows,"2026-11-22T00:00:00Z");
    assert.equal(saved.saved,true);
    assert.equal(saved.summary.newCount,1);
    assert.equal(captured.mode,"readwrite");
    assert.equal(captured.action,"put");
    assert.equal(captured.rows[0].record_id,"zambeel::PK::BL-01");
    assert.equal(captured.rows[0].saved_at,"2026-11-22T00:00:00Z");
    shouldFail = true;
    assert.equal(await saveSupplierCatalogSafely(rows,"2026-11-22T00:00:00Z"),false);
})().catch(error => { process.stderr.write(String(error)); process.exitCode = 1; });
"""
    result = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_marketplace_catalog_is_saved_locally_and_reused_for_matching():
    root = Path(__file__).resolve().parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")

    assert 'MARKETPLACE_CATALOG_STORE="marketplace-products"' in html
    assert 'indexedDB.open(SUPPLIER_CATALOG_DB,CATALOG_DB_VERSION)' in html
    assert "CATALOG_DB_VERSION=2" in html
    assert 'db.createObjectStore(MARKETPLACE_CATALOG_STORE,{keyPath:"record_id"})' in html
    assert 'saveMarketplaceCatalogSafely(rows,savedAt,country,currency)' in html
    assert 'loadSavedCatalogForMatching("marketplace")' in html
    assert 'loadSavedCatalogForMatching("supplier")' in html
    assert 'id="refreshSavedMarketplaceCatalog"' in html
    assert 'id="exportSavedMarketplaceCatalog"' in html
    assert 'id="clearSavedMarketplaceCatalog"' in html
    assert "row.country===country&&row.currency===currency" in html


def test_marketplace_catalog_storage_failure_keeps_imported_rows_available():
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for the marketplace catalog storage helper test")

    root = Path(__file__).resolve().parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    start = html.index("function buildCatalogImportSnapshot(")
    end = html.index("\nconst supplierCatalogEscape", start)
    helper = html[start:end]
    script = """
let shouldFail = false;
let captured = null;
async function marketplaceCatalogStore(mode,action,rows) {
    if (shouldFail) throw new Error("storage quota exceeded");
    if (action === "all") return [];
    captured = {mode,action,rows};
}
const console = { warn: () => {} };
const assert = require("node:assert/strict");
""" + helper + """
(async () => {
    const rows = [{product_id:"N-01",title:"Lamp",source:"noon",marketplace_price:80}];
    const saved = await saveMarketplaceCatalogSafely(rows,"2026-11-23T10:00:00Z","SA","SAR");
    assert.equal(saved.saved,true);
    assert.equal(saved.summary.newCount,1);
    assert.equal(captured.mode,"readwrite");
    assert.equal(captured.action,"put");
    assert.equal(captured.rows[0].record_id,"noon::SA::N-01");
    assert.equal(captured.rows[0].country,"SA");
    assert.equal(captured.rows[0].currency,"SAR");
    assert.equal(captured.rows[0].saved_at,"2026-11-23T10:00:00Z");
    shouldFail = true;
    assert.equal(await saveMarketplaceCatalogSafely(rows,"2026-11-23T10:00:00Z","SA","SAR"),false);
})().catch(error => { process.stderr.write(String(error)); process.exitCode = 1; });
"""
    result = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_catalog_import_snapshot_reports_new_and_changed_prices():
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for catalogue price-change detection")

    root = Path(__file__).resolve().parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    start = html.index("function buildCatalogImportSnapshot(")
    end = html.index("\nfunction catalogImportSummaryText", start)
    helper = html[start:end]
    script = """
const assert = require("node:assert/strict");
""" + helper + """
const oldSupplier = [
  {record_id:"zambeel::PK::A",product_cost:100,saved_at:"2026-11-22T10:00:00Z"},
  {record_id:"zambeel::PK::B",product_cost:50,saved_at:"2026-11-22T10:00:00Z"},
  {record_id:"zambeel::PK::C",product_cost:null,saved_at:"2026-11-22T10:00:00Z"}
];
const supplier = buildCatalogImportSnapshot([
  {supplier_id:"zambeel",country:"PK",product_id:"A",product_cost:125},
  {supplier_id:"zambeel",country:"PK",product_id:"B",product_cost:50},
  {supplier_id:"zambeel",country:"PK",product_id:"C",product_cost:40},
  {supplier_id:"zambeel",country:"PK",product_id:"D",product_cost:75}
],oldSupplier,"supplier","2026-11-23T10:00:00Z");
assert.deepStrictEqual(supplier.summary,{newCount:1,priceChangedCount:1,samePriceCount:1,uncomparedCount:1});
assert.equal(supplier.records[0].previous_price,100);
assert.equal(supplier.records[0].price_change_amount,25);
assert.equal(supplier.records[0].price_change_percent,25);
assert.equal(supplier.records[0].price_change_status,"price_changed");
assert.equal(supplier.records[0].previous_saved_at,"2026-11-22T10:00:00Z");
const marketplace = buildCatalogImportSnapshot(
  [{source:"noon",country:"SA",product_id:"X",marketplace_price:180}],
  [{record_id:"noon::SA::X",marketplace_price:200,saved_at:"2026-11-22T10:00:00Z"}],
  "marketplace","2026-11-23T10:00:00Z"
);
assert.equal(marketplace.summary.priceChangedCount,1);
assert.equal(marketplace.records[0].price_change_percent,-10);
"""
    result = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_saved_catalog_price_history_appends_supplier_and_marketplace_observations():
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for catalogue price history tests")

    root = Path(__file__).resolve().parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    start = html.index("function buildCatalogImportSnapshot(")
    end = html.index("\nfunction catalogImportSummaryText", start)
    helper = html[start:end]
    script = """
const assert = require("node:assert/strict");
""" + helper + """
const oldSupplier = [{
  record_id:"zambeel::PK::A",product_cost:100,currency:"PKR",
  captured_at:"2026-11-22T09:00:00Z",saved_at:"2026-11-22T10:00:00Z"
}];
const first = buildCatalogImportSnapshot([{
  supplier_id:"zambeel",country:"PK",product_id:"A",product_cost:125,
  currency:"PKR",captured_at:"2026-11-23T09:00:00Z"
}],oldSupplier,"supplier","2026-11-23T10:00:00Z");
assert.equal(first.records[0].price_history.length,2);
assert.deepStrictEqual(first.records[0].price_history.map(item=>item.price),[100,125]);
assert.equal(first.records[0].price_history[0].saved_at,"2026-11-22T10:00:00Z");
assert.equal(first.records[0].price_history[1].captured_at,"2026-11-23T09:00:00Z");
const second = buildCatalogImportSnapshot([{
  supplier_id:"zambeel",country:"PK",product_id:"A",product_cost:125,
  currency:"PKR",captured_at:"2026-11-24T09:00:00Z"
}],first.records,"supplier","2026-11-24T10:00:00Z");
assert.equal(second.records[0].price_history.length,3);
assert.deepStrictEqual(second.records[0].price_history.map(item=>item.price),[100,125,125]);
const oldMarketplace = [{
  record_id:"noon::SA::X",marketplace_price:200,currency:"SAR",
  saved_at:"2026-11-22T10:00:00Z",
  price_history:[
    {price:190,currency:"SAR",saved_at:"2026-11-21T10:00:00Z"},
    {price:200,currency:"SAR",saved_at:"2026-11-22T10:00:00Z"}
  ]
}];
const marketplace = buildCatalogImportSnapshot([{
  source:"noon",country:"SA",product_id:"X",marketplace_price:180,currency:"SAR",
  captured_at:"2026-11-23T09:00:00Z"
}],oldMarketplace,"marketplace","2026-11-23T10:00:00Z");
assert.equal(marketplace.records[0].price_history.length,3);
assert.deepStrictEqual(marketplace.records[0].price_history.map(item=>item.price),[190,200,180]);
assert.equal(marketplace.records[0].price_change_percent,-10);
const missing = buildCatalogImportSnapshot([{
  source:"noon",country:"SA",product_id:"X",marketplace_price:null,currency:"SAR"
}],marketplace.records,"marketplace","2026-11-24T10:00:00Z");
assert.equal(missing.records[0].price_history.length,3);
"""
    result = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_saved_catalog_views_render_escaped_price_history_in_both_catalogues():
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for catalogue price history rendering tests")

    root = Path(__file__).resolve().parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    assert "catalogHistoryColumn:" in html
    assert "قیمت کی ہسٹری" in html
    assert html.count("catalogPriceHistoryHtml(row,t)") == 3
    marketplace_start = html.index("async function renderSavedMarketplaceCatalog")
    marketplace_end = html.index('$("refreshSavedSupplierCatalog")', marketplace_start)
    marketplace_renderer = html[marketplace_start:marketplace_end]
    assert "catalogHistoryColumn" in marketplace_renderer
    start = html.index("const supplierCatalogEscape=")
    end = html.index("\nasync function renderSavedSupplierCatalog", start)
    helper = html[start:end]
    script = """
const assert = require("node:assert/strict");
""" + helper + """
const translations = {
  catalogHistoryEntries:"{count} price observations",
  catalogHistoryEmpty:"No price history recorded yet.",
  catalogHistoryImported:"Imported"
};
const output = catalogPriceHistoryHtml({
  currency:"PKR",
  price_history:[{
    price:100,currency:"PKR",
    captured_at:"<script>alert(1)</script>",
    saved_at:"2026-11-23T10:00:00Z"
  }]
},translations);
assert.match(output,/<details>/);
assert.match(output,/1 price observations/);
assert.match(output,/&lt;script&gt;/);
assert.doesNotMatch(output,/<script>/);
assert.match(catalogPriceHistoryHtml({price_history:[]},translations),/No price history recorded yet/);
"""
    result = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_saved_catalog_price_history_charts_group_valid_observations_by_currency_and_escape_labels():
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for catalogue price history chart tests")

    root = Path(__file__).resolve().parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    start = html.index("const supplierCatalogEscape=")
    end = html.index("\nasync function renderSavedSupplierCatalog", start)
    helper = html[start:end]
    script = """
const assert = require("node:assert/strict");
""" + helper + """
const translations = {
  catalogHistoryEntries:"{count} price observations",
  catalogHistoryEmpty:"No price history recorded yet.",
  catalogHistoryImported:"Imported",
  catalogHistoryChartTitle:"Price trend",
  catalogHistoryChartNeedsTwo:"A chart needs at least two valid observations in the same currency."
};
const output = catalogPriceHistoryHtml({
  currency:"PKR",
  price_history:[
    {price:100,currency:"PKR",saved_at:"2026-11-20T10:00:00Z"},
    {price:125,currency:"PKR",saved_at:"2026-11-21T10:00:00Z"},
    {price:150,currency:"SAR",saved_at:"2026-11-22T10:00:00Z"},
    {price:140,currency:"SAR",saved_at:"2026-11-23T10:00:00Z"},
    {price:null,currency:"PKR",saved_at:"2026-11-24T10:00:00Z"},
    {price:"not-a-price",currency:"PKR",saved_at:"2026-11-25T10:00:00Z"}
  ]
},translations);
assert.equal((output.match(/class="catalog-history-chart"/g)||[]).length,2);
assert.equal((output.match(/class="point"/g)||[]).length,4);
assert.match(output,/Price trend · PKR/);
assert.match(output,/Price trend · SAR/);
assert.doesNotMatch(output,/NaN/);
const one = catalogPriceHistoryHtml({
  currency:"PKR",
  price_history:[{price:10,currency:"PKR",saved_at:"2026-11-20T10:00:00Z"}]
},translations);
assert.match(one,/catalog-history-chart-note/);
assert.doesNotMatch(one,/<svg/);
const mixed = catalogPriceHistoryHtml({
  price_history:[
    {price:10,currency:"PKR",saved_at:"2026-11-20T10:00:00Z"},
    {price:20,currency:"SAR",saved_at:"2026-11-21T10:00:00Z"}
  ]
},translations);
assert.match(mixed,/same currency/);
assert.doesNotMatch(mixed,/<svg/);
const maliciousCurrency = '<img src=x onerror=alert(1)>';
const escaped = catalogPriceHistoryHtml({
  price_history:[
    {price:1,currency:maliciousCurrency,saved_at:"2026-11-20T10:00:00Z"},
    {price:2,currency:maliciousCurrency,saved_at:"2026-11-21T10:00:00Z"}
  ]
},translations);
assert.doesNotMatch(escaped,/<img/);
assert.match(escaped,/&lt;img/);
"""
    result = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr

def test_catalog_csv_parser_receives_supplier_or_marketplace_kind():
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for catalogue CSV parser tests")

    root = Path(__file__).resolve().parents[1]
    html = (root / "index.html").read_text(encoding="utf-8")
    parser_start = html.index("function parseSupplierQuoteCsv(source){")
    parser_end = html.index('$("downloadMarketCsvTemplate")', parser_start)
    catalog_start = html.index("function parseCatalogFile(text,which){")
    catalog_end = html.index("\nasync function loadCatalogCsv", catalog_start)
    parser = html[parser_start:parser_end]
    catalog_parser = html[catalog_start:catalog_end]
    script = parser + "\n" + catalog_parser + """
const assert = require("node:assert/strict");
const supplierCsv = [
  "product_id,title,supplier_id,supplier_name,product_cost,shipping_cost,moq,source_url,captured_at",
  "S-1,Lamp,zambeel,Zambeel,120,10,1,https://example.com/p,2026-11-28T10:00:00Z"
].join("\\n");
const supplier = parseCatalogFile(supplierCsv, "supplier");
assert.equal(supplier.length, 1);
assert.equal(supplier[0].supplier_id, "zambeel");
assert.equal(supplier[0].product_cost, 120);
assert.equal(supplier[0].shipping_cost, 10);
const marketplaceCsv = [
  "product_id,title,source,marketplace_price,marketplace_shipping_cost,marketplace_listing_url,marketplace_captured_at",
  "M-1,Lamp,noon,180,5,https://example.com/item,2026-11-28T10:00:00Z"
].join("\\n");
const marketplace = parseCatalogFile(marketplaceCsv, "marketplace");
assert.equal(marketplace.length, 1);
assert.equal(marketplace[0].source, "noon");
assert.equal(marketplace[0].marketplace_price, 180);
assert.equal(marketplace[0].marketplace_shipping_cost, 5);
assert.equal(marketplace[0].product_cost, undefined);
"""
    result = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "parseCatalogFile(await file.text(),which)" in html
