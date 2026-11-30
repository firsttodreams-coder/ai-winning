from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_catalogue_importers_show_review_containers_and_actions():
    html = (ROOT / "index.html").read_text(encoding="utf-8")

    assert 'id="catalogImportReview"' in html
    assert 'id="supplierCatalogImportReview"' in html
    assert 'data-catalog-import-action="approve"' in html
    assert 'data-catalog-import-action="cancel"' in html
    assert "Approve and save" in html
    assert "منظور کریں اور محفوظ کریں" in html


def test_matcher_csv_import_previews_without_writing_to_indexeddb():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    start = html.index("async function loadCatalogCsv(inputId,which){")
    end = html.index('\n$("supplierCatalogCsv")', start)
    importer = html[start:end]

    assert 'await queueCatalogImport(rows,which,"catalogImportReview","catalogMatchStatus")' in importer
    assert "saveSupplierCatalogSafely" not in importer
    assert "saveMarketplaceCatalogSafely" not in importer


def test_supplier_api_csv_import_previews_without_writing_to_indexeddb():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    start = html.index('$("runSupplierCatalogImport").addEventListener("click",async()=>{')
    end = html.index("\n});\nrenderSavedSupplierCatalog();", start)
    importer = html[start:end]

    assert 'queueCatalogImport(rows,"supplier","supplierCatalogImportReview","supplierCatalogImportStatus")' in importer
    assert "saveSupplierCatalogSafely" not in importer


def test_only_explicit_approval_saves_a_pending_catalogue():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    start = html.index("async function approveCatalogImport(kind){")
    end = html.index("\nfunction cancelCatalogImport", start)
    approval = html[start:end]

    assert "saveSupplierCatalogSafely(pending.rows,pending.savedAt)" in approval
    assert "saveMarketplaceCatalogSafely(pending.rows,pending.savedAt" in approval
    assert "if(!saved)" in approval
    assert "return false" in approval
    assert "pendingCatalogImports[kind]=null" in approval


def test_cancel_restores_previous_matching_rows_without_saving():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    start = html.index("function cancelCatalogImport(kind){")
    end = html.index("\nfunction bindCatalogImportReview", start)
    cancel = html[start:end]

    assert "supplierCatalogRows=pending.previousRows" in cancel
    assert "marketCatalogRows=pending.previousRows" in cancel
    assert "saved catalogue was not changed" in cancel
    assert "saveSupplierCatalogSafely" not in cancel
    assert "saveMarketplaceCatalogSafely" not in cancel


def test_queue_only_reads_existing_catalogue_and_marks_unreadable_history_unknown():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    start = html.index("async function queueCatalogImport(rows,kind,targetId,statusId){")
    end = html.index("\nasync function approveCatalogImport", start)
    queue = html[start:end]

    assert 'supplierCatalogStore("readonly","all")' in queue
    assert 'marketplaceCatalogStore("readonly","all")' in queue
    assert 'price_change_status:"price_unavailable"' in queue
    assert "supplierCatalogStore(\"readwrite\"" not in queue
    assert "marketplaceCatalogStore(\"readwrite\"" not in queue
    assert "pendingCatalogImports[kind]" in queue
    assert "previousTarget.innerHTML=\"\"" in queue
