from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

plt.rcParams["font.family"] = "DejaVu Sans"

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report"
FIG = OUT / "diagrams"
FIG.mkdir(exist_ok=True)
NAVY, BLUE, TEAL = "14324A", "1F6A8A", "2A8C82"


def box(ax, x, y, w, h, title, detail="", color="#EAF2F5", edge="#1F6A8A"):
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=.012,rounding_size=.02",
            facecolor=color,
            edgecolor=edge,
            linewidth=1.3,
        )
    )
    ax.text(
        x + w / 2,
        y + h * 0.66 if detail else y + h * 0.5,
        title,
        ha="center",
        va="center",
        fontsize=8.6,
        weight="bold",
        color="#14324A",
    )
    if detail:
        ax.text(
            x + w / 2,
            y + h * 0.29,
            detail,
            ha="center",
            va="center",
            fontsize=6.9,
            color="#354B58",
        )


def arr(ax, a, b, label="", color="#55717D", rad=0.0, dy=0.025, dx=0.0):
    if not color.startswith("#"):
        color = f"#{color}"
    ax.add_patch(
        FancyArrowPatch(
            a,
            b,
            arrowstyle="-|>",
            mutation_scale=11,
            linewidth=1.2,
            color=color,
            connectionstyle=f"arc3,rad={rad}",
        )
    )
    if label:
        ax.text(
            (a[0] + b[0]) / 2 + dx,
            (a[1] + b[1]) / 2 + dy,
            label,
            ha="center",
            va="center",
            fontsize=6.6,
            color="#354B58",
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.92, "pad": 1},
        )


def diagram(name, items, edges, note=""):
    fig, ax = plt.subplots(figsize=(11.6, 5.0))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")
    for item in items:
        box(ax, *item)
    for edge in edges:
        arr(ax, *edge)
    if note:
        ax.text(0.5, 0.04, note, ha="center", fontsize=7.6, color="#6A4538")
    fig.tight_layout(pad=0.25)
    fig.savefig(FIG / f"{name}.png", dpi=260, bbox_inches="tight", facecolor="white")
    fig.savefig(FIG / f"{name}.svg", bbox_inches="tight", facecolor="white")
    plt.close(fig)


diagram(
    "01_system_overview",
    [
        (0.02, 0.62, 0.16, 0.22, "Người dùng", "Trình duyệt (SPA + Admin)", "#F5F7F8"),
        (0.23, 0.62, 0.18, 0.22, "Frontend tĩnh", "HTML · CSS · ES modules\nLeaflet · ECharts · Esri", "#E5F3F1", "#2A8C82"),
        (0.46, 0.62, 0.17, 0.22, "Nginx", "static + proxy /api/\nrate limit · max 30 MB", "#E5F3F1", "#2A8C82"),
        (0.69, 0.62, 0.27, 0.22, "FastAPI (API v1)", "VN_WQI · AWQI · GB 3838\nAdmin CSV + Auth token", "#E7EEF8", "#496B9B"),
        (0.04, 0.15, 0.21, 0.22, "Nguồn dữ liệu", "Zenodo HCMC (CC-BY-4.0)\nFigshare CNEMC · CSV Admin", "#F5F7F8"),
        (0.32, 0.15, 0.24, 0.22, "ETL & Làm sạch", "load_vn_hcmc · load_weekly\ncleaning · impute · forecast*", "#F4ECF7", "#82618B"),
        (0.63, 0.15, 0.17, 0.22, "PostgreSQL 16", "9 bảng OLTP · MVCC\nRANGE partition năm", "#F5F1E7", "#A48544"),
        (0.83, 0.15, 0.15, 0.22, "Apache Parquet", "Hive dataset_id/year\nnén Snappy · S3*", "#EAF2F5", "#1F6A8A"),
    ],
    [
        ((0.18, 0.76), (0.23, 0.76), "giao diện", "#55717D", 0.0, 0.03),
        ((0.41, 0.76), (0.46, 0.76), "tệp tĩnh", "#55717D", 0.0, 0.03),
        ((0.63, 0.76), (0.69, 0.76), "/api/v1/*", "#55717D", 0.0, 0.03),
        ((0.69, 0.68), (0.63, 0.68), "JSON/CSV/Parquet", TEAL, 0.0, -0.035),
        ((0.46, 0.68), (0.41, 0.68), "response", TEAL, 0.0, -0.035),
        ((0.25, 0.26), (0.32, 0.26), "MD5/ZIP", "#82618B", 0.0, 0.03),
        ((0.56, 0.26), (0.63, 0.26), "SQLAlchemy", "#82618B", 0.0, 0.03),
        ((0.56, 0.20), (0.83, 0.11), "ghi Parquet", "#1F6A8A", 0.14, -0.025),
        ((0.75, 0.62), (0.72, 0.37), "đọc / nạp Admin", "#496B9B", 0.0, 0.0, -0.06),
        ((0.88, 0.62), (0.90, 0.37), "xuất / mirror*", "#1F6A8A", 0.0, 0.0, 0.055),
    ],
    "* Mirror S3 Parquet (WATERDASH_PARQUET_S3_BUCKET) và dự báo CODMn (ml/artifacts) là tùy chọn theo cấu hình.",
)

diagram(
    "02_cloud_architecture",
    [
        (0.06, 0.60, 0.23, 0.21, "Nginx container", "host :8080 → :80\nstatic · proxy · 30m upload", "#E5F3F1", "#2A8C82"),
        (0.38, 0.60, 0.25, 0.21, "API container (FastAPI)", "Uvicorn :8000 · non-root\ncap_drop ALL · healthcheck", "#E7EEF8", "#496B9B"),
        (0.71, 0.60, 0.23, 0.21, "PostgreSQL 16", "postgres:16-alpine :5432\nRANGE partition · volume pgdata", "#F5F1E7", "#A48544"),
        (0.06, 0.20, 0.23, 0.21, "ETL one-shot", "profile etl (chạy theo lệnh)\nload_vn_hcmc · load_weekly", "#F4ECF7", "#82618B"),
        (0.38, 0.20, 0.25, 0.21, "Apache Parquet & Host Files", "/data/parquet (Hive · Snappy)\nCSV thô · model ML (:ro API)", "#EAF2F5", "#1F6A8A"),
        (0.71, 0.20, 0.23, 0.21, "Compose bridge", "DNS nội bộ theo tên service\nweb → api → postgres", "#EEF2F3", "#7A8B93"),
    ],
    [
        ((0.29, 0.705), (0.38, 0.705), "HTTP nội bộ"),
        ((0.63, 0.705), (0.71, 0.705), "psycopg v3 / SQL"),
        ((0.29, 0.305), (0.38, 0.305), "đọc CSV / ghi Parquet"),
        ((0.505, 0.41), (0.505, 0.60), "đọc model / ghi Parquet", "#1F6A8A", 0.0, 0.04, 0.095),
        ((0.29, 0.36), (0.73, 0.60), "ghi bảng + partition", "#82618B", -0.06, -0.045, -0.09),
    ],
    "Kiến trúc self-hosted trên một host Docker Compose; các tài nguyên AWS (RDS, S3 Parquet, Athena, CloudFront, ECS) chỉ ở trạng thái thiết kế.",
)

diagram(
    "03_deployment",
    [
        (0.02, 0.44, 0.16, 0.22, "Docker Host", "OS / CPU / RAM\nchưa ghi nhận trên server", "#F5F7F8"),
        (0.24, 0.68, 0.22, 0.20, "web service", "nginx:1.27-alpine\nport 80 (depends API healthy)", "#E5F3F1", "#2A8C82"),
        (0.24, 0.41, 0.22, 0.20, "api service", "Python 3.11 · Uvicorn :8000\nuser waterdash · healthcheck", "#E7EEF8", "#496B9B"),
        (0.24, 0.14, 0.22, 0.20, "postgres service", "postgres:16-alpine :5432\npg_isready · volume pgdata", "#F5F1E7", "#A48544"),
        (0.55, 0.68, 0.22, 0.20, "web bind mount (:ro)", "web/ + nginx default.conf\nkhông bước build Node", "#F5F7F8"),
        (0.55, 0.41, 0.22, 0.20, "data/parquet & ml/", "parquet :rw (API/ETL)\nml/artifacts :ro (API)", "#EAF2F5", "#1F6A8A"),
        (0.55, 0.14, 0.22, 0.20, "volume pgdata", "CSDL PostgreSQL 16\ndurability nội bộ host", "#F5F1E7", "#A48544"),
        (0.83, 0.46, 0.15, 0.22, "Client", "HTTP host :8080\nTLS chưa bật mặc định", "#F5F7F8"),
    ],
    [
        ((0.18, 0.58), (0.24, 0.77), "Compose"),
        ((0.18, 0.54), (0.24, 0.51), "Compose"),
        ((0.18, 0.50), (0.24, 0.24), "Compose"),
        ((0.46, 0.78), (0.55, 0.78), "mount :ro"),
        ((0.46, 0.51), (0.55, 0.51), "mount"),
        ((0.46, 0.24), (0.55, 0.24), "volume"),
        ((0.35, 0.34), (0.35, 0.41), "healthy", "#A48544", 0.0, 0.0, 0.04),
        ((0.35, 0.61), (0.35, 0.68), "healthy", "#496B9B", 0.0, 0.0, 0.04),
        ((0.35, 0.88), (0.905, 0.68), "HTTP :8080 → 80 · /api", "#2A8C82", -0.22, 0.08),
    ],
    "Profile etl và test (kèm container postgres-test) chỉ khởi chạy theo lệnh, không phải dịch vụ thường trực.",
)

diagram(
    "04_data_flow",
    [
        (0.02, 0.60, 0.16, 0.23, "Nguồn", "Zenodo HCMC\nFigshare · CSV Admin", "#F5F7F8"),
        (0.21, 0.60, 0.17, 0.23, "Tải & Khảo sát", "MD5 + ZipSlip guard\nInspect định dạng/cột", "#EEF2F3", "#7A8B93"),
        (0.41, 0.60, 0.17, 0.23, "Làm sạch", "ok / suspect / invalid\ngiữ raw · NULL invalid", "#EAF2F5"),
        (0.61, 0.60, 0.18, 0.23, "Biến đổi & Chuẩn", "impute ≤4w · forecast*\nVN_WQI / AWQI / GB", "#F4ECF7", "#82618B"),
        (0.82, 0.60, 0.16, 0.23, "Lưu trữ kép", "PostgreSQL 16\n+ Hive Parquet", "#F5F1E7", "#A48544"),
        (0.09, 0.14, 0.20, 0.21, "Browser", "Dashboard + Wizard Admin\n(/api/v1/*)", "#F5F7F8"),
        (0.38, 0.14, 0.21, 0.21, "Nginx", "rate limit 20 r/s · burst 40\nclient_max_body_size 30m", "#E5F3F1", "#2A8C82"),
        (0.68, 0.14, 0.24, 0.21, "FastAPI Backend", "router → service → repo\nX-Admin-Token · SQLAlchemy", "#E7EEF8", "#496B9B"),
    ],
    [
        ((0.18, 0.715), (0.21, 0.715), ""),
        ((0.38, 0.715), (0.41, 0.715), ""),
        ((0.58, 0.715), (0.61, 0.715), ""),
        ((0.79, 0.715), (0.82, 0.715), ""),
        ((0.29, 0.265), (0.38, 0.265), "request", "#55717D", 0.0, 0.025),
        ((0.59, 0.265), (0.68, 0.265), "forward", "#55717D", 0.0, 0.025),
        ((0.86, 0.60), (0.86, 0.35), "đọc / ghi", "#A48544", 0.0, 0.0, -0.05),
        ((0.68, 0.205), (0.59, 0.205), "response", TEAL, 0.0, -0.03),
        ((0.38, 0.205), (0.29, 0.205), "JSON / CSV / Parquet", TEAL, 0.0, -0.03),
    ],
    "* Nội suy tuyến tính và dự báo CODMn (ML) chạy trong luồng ETL/Admin khi phù hợp cấu hình và có artifact mô hình.",
)

diagram(
    "05_request_workflow",
    [
        (0.02, 0.54, 0.16, 0.26, "1 · Client", "GET đọc chuẩn/dữ liệu\nPOST/PUT/DELETE Admin", "#F5F7F8"),
        (0.21, 0.54, 0.17, 0.26, "2 · Nginx", "limit_req 20 r/s\nbody max 30 MB", "#E5F3F1", "#2A8C82"),
        (0.41, 0.54, 0.18, 0.26, "3 · FastAPI", "Pydantic v2 · AdminAuth\nrouter → service → repo", "#E7EEF8", "#496B9B"),
        (0.62, 0.54, 0.18, 0.26, "4 · PG16 / Parquet", "SQLAlchemy Core · pool\nMVCC + Hive Parquet", "#F5F1E7", "#A48544"),
        (0.83, 0.54, 0.15, 0.26, "5 · Response", "JSON · text/csv\n.parquet (Snappy)", "#EAF2F5"),
    ],
    [
        ((0.18, 0.67), (0.21, 0.67), ""),
        ((0.38, 0.67), (0.41, 0.67), ""),
        ((0.59, 0.67), (0.62, 0.67), ""),
        ((0.80, 0.67), (0.83, 0.67), ""),
    ],
    "Luồng đọc: truy vấn tham số hóa trên PostgreSQL 16 + chấm chuẩn (VN_WQI / AWQI / GB 3838). Luồng Admin: kiểm tra token → làm sạch CSV → transaction PG16 + Parquet.",
)

diagram(
    "06_database_storage",
    [
        (0.02, 0.64, 0.19, 0.20, "Zenodo / Figshare", "HCMC 2013–2024\nCNEMC 2007–2018", "#F5F7F8"),
        (0.02, 0.26, 0.19, 0.20, "Admin CSV Upload", "wide/long · max 25 MB\n4-step cleaning rules", "#E5F3F1", "#2A8C82"),
        (0.28, 0.70, 0.31, 0.18, "Danh mục & Cấu hình (4 bảng)", "datasets · dataset_meta\ncleaning_rule_sets · app_settings", "#EAF2F5"),
        (0.28, 0.44, 0.31, 0.20, "sites & measurements", "RANGE partition theo năm (2007–2027)\n+ measurements_default (22 phân vùng)", "#F5F1E7", "#A48544"),
        (0.28, 0.18, 0.31, 0.18, "Nội suy & Dự báo (3 bảng)", "imputed_values · imputation_eval\nforecasts (CODMn)", "#F4ECF7", "#82618B"),
        (0.67, 0.56, 0.30, 0.24, "PostgreSQL 16 (OLTP)", "9 bảng · 7 bảng gắn PK dataset_id (+ 2 toàn cục)\nConnection Pool + MVCC · volume pgdata", "#E7EEF8", "#496B9B"),
        (0.67, 0.18, 0.30, 0.24, "Apache Parquet Lake", "dataset_id=<id>/year=<YYYY>/measurements.parquet\n+ imputed.parquet (Snappy · tùy chọn S3*)", "#EAF2F5", "#1F6A8A"),
    ],
    [
        ((0.21, 0.74), (0.28, 0.79), "ETL"),
        ((0.21, 0.70), (0.28, 0.56), "parse"),
        ((0.21, 0.36), (0.28, 0.50), "ingest"),
        ((0.21, 0.32), (0.28, 0.27), "presets"),
        ((0.59, 0.79), (0.67, 0.70), "ORM/Core"),
        ((0.59, 0.54), (0.67, 0.65), "partition"),
        ((0.59, 0.27), (0.67, 0.60), "tx", "#496B9B", 0.0, -0.08, -0.015),
        ((0.59, 0.50), (0.67, 0.32), "PyArrow", "#1F6A8A", 0.0, 0.06, -0.01),
    ],
    "CSDL PostgreSQL 16 phục vụ truy vấn đa tập dữ liệu thời gian thực; Apache Parquet phục vụ xuất dữ liệu cột và phân tích Big Data.",
)


def font(run, size=12, bold=None, italic=None, color=None):
    run.font.name = "Times New Roman"
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Times New Roman")
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def field(p, instr):
    r = p.add_run()
    a = OxmlElement("w:fldChar")
    a.set(qn("w:fldCharType"), "begin")
    b = OxmlElement("w:instrText")
    b.set(qn("xml:space"), "preserve")
    b.text = instr
    c = OxmlElement("w:fldChar")
    c.set(qn("w:fldCharType"), "separate")
    t = OxmlElement("w:t")
    t.text = "Cập nhật khi mở bằng Word"
    d = OxmlElement("w:fldChar")
    d.set(qn("w:fldCharType"), "end")
    for x in [a, b, c, t, d]:
        r._r.append(x)


def para(doc, text="", bold_prefix=None, style=None, center=False):
    p = doc.add_paragraph(style=style or "Normal")
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if bold_prefix and text.startswith(bold_prefix):
        font(p.add_run(bold_prefix), bold=True, color=NAVY)
        p.add_run(text[len(bold_prefix) :])
    else:
        p.add_run(text)
    return p


def index_line(doc, label, page):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.left_indent = Cm(0)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.tab_stops.add_tab_stop(Cm(15.1), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
    p.add_run(label)
    p.add_run(f"\t{page}")
    return p


def heading(doc, text, level=2):
    p = doc.add_heading(text, level=level)
    p.paragraph_format.keep_with_next = True
    return p


def table(doc, headers, rows, widths=None, size=9):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, s in enumerate(headers):
        c = t.rows[0].cells[i]
        sh = OxmlElement("w:shd")
        sh.set(qn("w:fill"), NAVY)
        c._tc.get_or_add_tcPr().append(sh)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        font(p.add_run(s), size, bold=True, color="FFFFFF")
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            c = cells[i]
            c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if ri % 2:
                sh = OxmlElement("w:shd")
                sh.set(qn("w:fill"), "F2F6F8")
                c._tc.get_or_add_tcPr().append(sh)
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            p.add_run(str(v))
            for r in p.runs:
                font(r, size)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return t


def fig(doc, n, name, caption):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_together = True
    p.add_run().add_picture(str(FIG / f"{name}.png"), width=Inches(6.08))
    p = doc.add_paragraph(style="Caption")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font(p.add_run(f"Hình {n}. {caption}"), 10, italic=True, color=NAVY)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font(
        p.add_run("Nguồn: Nhóm thực hiện, dựng từ cấu hình và mã nguồn trong workspace."),
        9,
        italic=True,
        color="5F6B73",
    )


def ui_fig(doc, n, filename, caption):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_together = True
    p.add_run().add_picture(str(OUT / "latex/figures" / filename), width=Inches(6.08))
    p = doc.add_paragraph(style="Caption")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font(p.add_run(f"Hình {n}. {caption}"), 10, italic=True, color=NAVY)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font(
        p.add_run("Nguồn: Ảnh chụp giao diện do nhóm cung cấp; chỉ minh họa UI, không xác minh trạng thái triển khai hoặc hiệu năng."),
        9,
        italic=True,
        color="5F6B73",
    )


def chapter(doc, title):
    doc.add_page_break()
    heading(doc, title, 1)


def build():
    metrics = json.loads((ROOT / "ml/artifacts/metrics.json").read_text(encoding="utf-8"))
    doc = Document()
    s = doc.sections[0]
    s.page_width = Cm(21)
    s.page_height = Cm(29.7)
    s.top_margin = Cm(2.5)
    s.bottom_margin = Cm(2.5)
    s.left_margin = Cm(2.8)
    s.right_margin = Cm(2.5)
    s.header_distance = Cm(1.1)
    s.footer_distance = Cm(1.2)
    s.different_first_page_header_footer = True
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    normal.font.size = Pt(12)
    normal.paragraph_format.line_spacing = 1.18
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.first_line_indent = Cm(0.8)
    for name, size, color in [("Heading 1", 16, NAVY), ("Heading 2", 13, BLUE), ("Heading 3", 12, NAVY)]:
        st = doc.styles[name]
        st.font.name = "Times New Roman"
        st._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor.from_string(color)
    doc.styles["Caption"].font.name = "Times New Roman"
    doc.styles["Caption"]._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    doc.styles["Caption"].font.size = Pt(10)
    doc.core_properties.title = "Báo cáo bài tập lớn Điện toán đám mây — waterdash"
    doc.core_properties.author = "Nhóm 9"
    logo = ROOT / "web/assets/hcmut-logo.png"
    h = s.header.paragraphs[0]
    if logo.exists():
        h.add_run().add_picture(str(logo), height=Cm(0.55))
    font(h.add_run("   Trường Đại học Bách khoa – ĐHQG TP.HCM  |  Khoa KH&KT Máy tính"), 8, bold=True, color=NAVY)
    f = s.footer.paragraphs[0]
    f.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    font(f.add_run("Điện toán đám mây  ·  Trang "), 9, color="5F6B73")
    field(f, "PAGE")

    for text, size in [
        ("ĐẠI HỌC QUỐC GIA THÀNH PHỐ HỒ CHÍ MINH", 14),
        ("TRƯỜNG ĐẠI HỌC BÁCH KHOA", 14),
        ("KHOA KHOA HỌC VÀ KỸ THUẬT MÁY TÍNH", 13),
    ]:
        p = para(doc, text, center=True)
        p.runs[0].font.size = Pt(size)
        p.runs[0].bold = True
    doc.add_paragraph()
    p = para(doc, center=True)
    if logo.exists():
        p.add_run().add_picture(str(logo), width=Cm(3.6))
    for _ in range(2):
        doc.add_paragraph()
    p = para(doc, "BÁO CÁO BÀI TẬP LỚN", center=True)
    font(p.runs[0], 22, True, color=NAVY)
    p = para(doc, "ĐIỆN TOÁN ĐÁM MÂY (CLOUD COMPUTING · CO3141)", center=True)
    font(p.runs[0], 16, True, color=BLUE)
    p = para(doc, "HỆ THỐNG GIÁM SÁT, LÀM SẠCH, NỘI SUY VÀ DỰ BÁO\nCHẤT LƯỢNG NƯỚC WATERDASH", center=True)
    font(p.runs[0], 15, True, color=NAVY)
    p = para(doc, "Kiến trúc PostgreSQL 16 + Apache Parquet, chuẩn VN_WQI/AWQI/GB 3838 và cổng Admin", center=True)
    font(p.runs[0], 11, italic=True, color="5F6B73")
    doc.add_paragraph()
    table(
        doc,
        ["STT", "Họ và tên", "MSSV"],
        [
            ("1", "Đỗ Đăng Khoa", "2311581"),
            ("2", "Lê Hoàng Tân", "2313050"),
            ("3", "Nguyễn Hưng Thịnh", "2313287"),
            ("4", "Đoàn Mạnh Tất", "2313074"),
        ],
        [2, 8, 4],
        11,
    )
    para(doc, "Giảng viên hướng dẫn: TS. Nguyễn Quang Hùng", center=True).runs[0].bold = True
    para(doc, "Nhóm: 09     Môn học: Điện toán đám mây (CO3141)", center=True)

    doc.add_page_break()
    heading(doc, "LỜI CẢM ƠN", 1)
    para(
        doc,
        "Nhóm thực hiện xin chân thành cảm ơn TS. Nguyễn Quang Hùng đã hướng dẫn và đóng góp nhiều nhận xét quan trọng trong quá trình thực hiện bài tập lớn môn Điện toán đám mây, đặc biệt là định hướng chuyển dịch sang cơ sở dữ liệu phân tán có phân vùng, hỗ trợ chuẩn đánh giá chất lượng nước của Việt Nam và xây dựng công cụ tiền xử lý dữ liệu CSV tổng quát.",
    )
    para(
        doc,
        "Báo cáo được cập nhật từ mã nguồn, tài liệu, cấu hình và kết quả kiểm thử thực tế trên PostgreSQL 16 trong workspace đến ngày 22/12/2026 (sau merge commit dbc0412); những phần thuộc kế hoạch hoặc chưa có bằng chứng triển khai ngoài hạ tầng Cloud công cộng được phân biệt rõ.",
    )
    para(doc, "Nhóm thực hiện", center=True).alignment = WD_ALIGN_PARAGRAPH.RIGHT

    doc.add_page_break()
    heading(doc, "MỤC LỤC", 1)
    for label, sec in [
        ("Lời cảm ơn", "Đầu tài liệu"),
        ("Danh mục hình", "Đầu tài liệu"),
        ("Danh mục bảng", "Đầu tài liệu"),
        ("Danh mục từ viết tắt", "Đầu tài liệu"),
        ("Chương 1. Giới thiệu đề tài", "Chương 1"),
        ("Chương 2. Cơ sở lý thuyết và công nghệ", "Chương 2"),
        ("Chương 3. Phân tích và thiết kế kiến trúc Cloud", "Chương 3"),
        ("Chương 4. Hiện thực và triển khai Cloud", "Chương 4"),
        ("Chương 5. Kiểm thử và đánh giá", "Chương 5"),
        ("Chương 6. Kết luận và hướng phát triển", "Chương 6"),
        ("Tài liệu tham khảo", "Cuối tài liệu"),
        ("Phụ lục A. Phương án AWS ở trạng thái thiết kế", "Phụ lục A"),
    ]:
        index_line(doc, label, sec)

    doc.add_page_break()
    heading(doc, "DANH MỤC HÌNH", 1)
    for label, sec in [
        ("Hình 1. Sơ đồ tổng quan hệ thống waterdash", "Mục 1.4"),
        ("Hình 2. Kiến trúc triển khai self-hosted PostgreSQL 16 + Parquet", "Mục 3.2"),
        ("Hình 3. Sơ đồ triển khai Docker Compose", "Mục 4.1"),
        ("Hình 4. Luồng dữ liệu từ nguồn qua ETL/Admin đến API và trình duyệt", "Mục 4.2"),
        ("Hình 5. Luồng request đọc chuẩn hóa và giao dịch ghi Admin", "Mục 4.2"),
        ("Hình 6. Cấu trúc dữ liệu PostgreSQL 16 (9 bảng, 22 phân vùng) và Parquet", "Mục 4.3"),
        ("Hình 7. Trang Tổng quan 10 trạm mẫu trên nền Esri World Topo Map (Hoàng Sa/Trường Sa)", "Mục 4.4"),
        ("Hình 8. Trang Tổng quan 47 trạm Bắc TP.HCM theo chuẩn VN_WQI", "Mục 4.4"),
        ("Hình 9. Trang chi tiết trạm #RDN1 TP.HCM và nút xuất CSV/Parquet", "Mục 4.4"),
        ("Hình 10. Trang Cấu hình chuyển đổi đa tập dữ liệu và đa chuẩn", "Mục 4.4"),
        ("Hình 11. Trang Quản trị (#/admin) Bước 3–4 làm sạch và nạp dữ liệu", "Mục 4.4"),
        ("Hình 12. Trang chi tiết điểm quan trắc CNEMC với dự báo CODMn", "Mục 4.4"),
        ("Hình 13. Trang đánh giá phương pháp nội suy tuyến tính trên tập CNEMC", "Mục 4.4"),
    ]:
        index_line(doc, label, sec)

    doc.add_page_break()
    heading(doc, "DANH MỤC BẢNG", 1)
    for label, sec in [
        ("Bảng 1. Thang phân mức của VN_WQI (6 bậc) và AWQI (5 bậc)", "Mục 2.4"),
        ("Bảng 2. Lựa chọn công nghệ chính trong kiến trúc nâng cấp", "Mục 2.5"),
        ("Bảng 3. Trạng thái xác minh các thành phần theo cấu hình và ROADMAP", "Mục 3.3"),
        ("Bảng 4. Cấu hình các service trong Docker Compose", "Mục 4.1"),
        ("Bảng 5. Nhóm endpoint API v1 công khai và Admin được bảo vệ", "Mục 4.3"),
        ("Bảng 6. Cơ chế bảo mật hiện có và giới hạn xác minh", "Mục 4.5"),
        ("Bảng 7. Kết quả CODMn trong ml/artifacts/metrics.json", "Mục 5.1"),
        ("Bảng 8. Bằng chứng kiểm thử và vận hành tại workspace (22/12/2026)", "Mục 5.2"),
        ("Bảng 9. So sánh kiến trúc lưu trữ và vận hành trước và sau nâng cấp", "Mục 5.3"),
    ]:
        index_line(doc, label, sec)

    doc.add_page_break()
    heading(doc, "DANH MỤC TỪ VIẾT TẮT", 1)
    table(
        doc,
        ["Từ viết tắt", "Ý nghĩa"],
        [
            ("API", "Application Programming Interface"),
            ("AWQI", "Weighted Arithmetic Water Quality Index (theo ngưỡng QCVN 08:2023/BTNMT)"),
            ("BREM", "Trung tâm Quan trắc Kỹ thuật Tài nguyên và Môi trường Bình Dương"),
            ("CI/CD", "Continuous Integration / Continuous Delivery"),
            ("CNEMC", "China National Environmental Monitoring Centre"),
            ("CSV", "Comma-Separated Values"),
            ("DDL", "Data Definition Language"),
            ("DOI", "Digital Object Identifier"),
            ("ETL", "Extract, Transform, Load"),
            ("ML", "Machine Learning"),
            ("MVCC", "Multi-Version Concurrency Control"),
            ("OLTP", "Online Transaction Processing"),
            ("QCVN", "Quy chuẩn kỹ thuật quốc gia (QCVN 08:2023/BTNMT)"),
            ("RDS", "Amazon Relational Database Service"),
            ("SPA", "Single-Page Application"),
            ("TLS", "Transport Layer Security"),
            ("VN_WQI", "Chỉ số chất lượng nước Việt Nam theo Quyết định 1460/QĐ-TCMT"),
            ("WQI", "Water Quality Index; dữ liệu gốc không có cột WQI, VN_WQI/AWQI được API tính động; mô hình ML chỉ dự báo CODMn"),
        ],
        [3.8, 11.7],
        9.5,
    )

    chapter(doc, "CHƯƠNG 1. GIỚI THIỆU ĐỀ TÀI")
    heading(doc, "1.1. Bối cảnh và vấn đề")
    para(
        doc,
        "Dữ liệu quan trắc chất lượng nước mặt thường có cấu trúc không đồng nhất (dạng wide hoặc long), phát sinh giá trị lỗi do cảm biến, khoảng trống thời gian và khác biệt giữa các quy chuẩn đánh giá theo từng quốc gia. Hệ thống waterdash chuẩn hóa dữ liệu nguồn, lưu trữ phục vụ truy vấn đa tập dữ liệu, đánh giá theo chuẩn Việt Nam (VN_WQI, AWQI) hoặc Trung Quốc (GB 3838-2002), nội suy khoảng thiếu ngắn và dự báo CODMn trước một tuần.",
    )
    para(
        doc,
        "Sau phiên bản đầu dùng SQLite chỉ đọc, hệ thống đã được nâng cấp để giải quyết ba vấn đề cốt lõi: thay SQLite bằng PostgreSQL 16 có phân vùng theo năm kết hợp Apache Parquet nén Snappy cho phân tích Big Data; bổ sung bộ chuẩn VN_WQI (QĐ 1460/QĐ-TCMT) và AWQI (QCVN 08:2023/BTNMT) cùng bộ dữ liệu thật phía Bắc TP.HCM 2013–2024; và cung cấp cổng Admin làm sạch CSV tùy ý có bảo vệ bằng token.",
    )
    heading(doc, "1.2. Mục tiêu và phạm vi")
    para(
        doc,
        "Hệ thống quản lý song song hai bộ dữ liệu gốc kèm bộ dữ liệu tùy chỉnh do Admin nạp qua giao diện web: (1) vn-hcmc-2013-2024 làm mặc định với 47 trạm sông–kênh phía Bắc TP.HCM (lưu vực Sài Gòn–Đồng Nai, 2013–2024, 7 chỉ báo pH, DO, COD, NH4N, NO2N, TSS, Coliform, Zenodo DOI 10.5281/zenodo.23800911, giấy phép CC-BY-4.0); (2) cnemc-weekly với 149 điểm CNEMC (2007–2018, 4 chỉ báo CODMn, NH4N, DO, pH, Figshare) kèm nội suy và dự báo CODMn.",
    )
    para(
        doc,
        "Phạm vi kiểm chứng hiện tại gồm triển khai container bằng Docker Compose (postgres, api, web, etl, postgres-test, test), kiểm thử tự động trên PostgreSQL 16 thật, smoke test API và xuất Parquet cục bộ. Triển khai AWS (RDS PostgreSQL 16, S3 Parquet, Glue/Athena, CloudFront, ECS, SageMaker) trong tài liệu docs/aws/ nằm ở trạng thái thiết kế; hiệu năng tải thực tế, CPU/RAM server thật và chi phí Cloud chưa có số đo trong workspace.",
    )
    heading(doc, "1.3. Phương pháp khảo sát")
    para(
        doc,
        "Nhóm đối chiếu trực tiếp mã nguồn tại commit dbc0412 (backend/, deploy/, web/, docs/aws/) và chạy kiểm thử thực tế trên container PostgreSQL 16 (ruff check, pytest -q, load_vn_hcmc, load_weekly, API smoke checks). Mọi hạng mục được phân loại minh bạch: Implemented, Configured, Verified (local Docker), Designed / Planned hoặc Unverified.",
    )
    heading(doc, "1.4. Cấu trúc báo cáo")
    para(
        doc,
        "Chương 2 trình bày nền tảng công nghệ Cloud, PostgreSQL 16, Apache Parquet và cơ sở toán học của ba chuẩn đánh giá nước mặt. Chương 3 phân tích kiến trúc lai OLTP + Data Lake và biên triển khai. Chương 4 mô tả hiện thực Compose, ETL, đa chuẩn, Admin Wizard, lưu trữ và bảo mật. Chương 5 trình bày kết quả dữ liệu, ML, kiểm thử thực nghiệm trên PostgreSQL 16 và đánh giá kiến trúc. Chương 6 kết luận và đề xuất hướng phát triển; Phụ lục A tóm tắt thiết kế AWS.",
    )
    fig(doc, 1, "01_system_overview", "Sơ đồ tổng quan hệ thống waterdash với PostgreSQL 16, Apache Parquet, bộ chuẩn đa quy chuẩn và cổng Admin.")

    chapter(doc, "CHƯƠNG 2. CƠ SỞ LÝ THUYẾT VÀ CÔNG NGHỆ")
    heading(doc, "2.1. Cloud Computing và mô hình triển khai")
    para(
        doc,
        "Theo NIST SP 800-145, điện toán đám mây cung cấp truy cập mạng theo nhu cầu tới tài nguyên tính toán và lưu trữ có khả năng cấu hình linh hoạt [1]. Ở mức hiện thực trong workspace, waterdash đóng gói toàn bộ thành phần qua Docker Compose (postgres, api, web, etl, test), cho phép chạy đồng nhất trên máy phát triển, máy chủ self-hosted hoặc làm ảnh container chuẩn cho ECS/RDS trong thiết kế AWS.",
    )
    heading(doc, "2.2. Container, reverse proxy và giới hạn tải upload")
    para(
        doc,
        "Dockerfile dùng multi-stage build từ nền python:3.11-slim tách thành ba target: test (chứa pytest, ruff, coverage), api (user non-root waterdash, healthcheck) và ml (entrypoint SageMaker) [2]. Docker Compose điều phối khởi động theo điều kiện service_healthy (postgres healthy → api healthy → web) trên mạng bridge nội bộ [3], [6]. Nginx 1.27 phục vụ SPA tĩnh, áp dụng limit_req 20 request/giây (burst 40, nodelay) [4], [5] và nâng client_max_body_size lên 30 MB cho tuyến /api/ để tiếp nhận file CSV upload từ trang Admin.",
    )
    heading(doc, "2.3. PostgreSQL 16 phân vùng và Apache Parquet Data Lake")
    para(
        doc,
        "So với SQLite khóa ghi toàn file, PostgreSQL 16 sử dụng cơ chế MVCC ở mức dòng và Connection Pool (pool_size=5, max_overflow=10, pool_pre_ping=True, pool_recycle=1800) qua SQLAlchemy 2.0 Core và driver psycopg v3, cho phép người dùng truy vấn đọc đồng thời với thao tác nạp dữ liệu của Admin [12], [13]. Bảng measurements được khai báo PARTITION BY RANGE (date) với 21 phân vùng năm (2007–2027) và 1 phân vùng DEFAULT (22 phân vùng con), giúp tỉa phân vùng theo thời gian và giới hạn kích thước chỉ mục.",
    )
    para(
        doc,
        "Song song với lớp OLTP là kho dữ liệu dạng cột Apache Parquet nén Snappy thông qua PyArrow, tổ chức theo chuẩn phân vùng Hive (dataset_id=<id>/year=<YYYY>/measurements.parquet và imputed.parquet) [14]. Định dạng cột cho phép đọc chọn lọc theo cột/năm trong các công cụ phân tích như Amazon Athena, Apache Spark hoặc AWS Glue mà không gây tải cho cơ sở dữ liệu phục vụ dashboard.",
    )
    heading(doc, "2.4. Bộ ba tiêu chuẩn đánh giá chất lượng nước")
    para(
        doc,
        "Hệ thống sử dụng mẫu thiết kế Strategy (backend/app/domain/standards/) chuẩn hóa tên chỉ báo qua bảng ánh xạ biệt danh (ví dụ N-NH4 → NH4N, Temperature → Temp) và chấm điểm đồng nhất theo ba quy chuẩn:",
    )
    para(
        doc,
        "1) VN_WQI (Quyết định 1460/QĐ-TCMT ngày 12/11/2019): Tính oxy hòa tan bão hòa theo đa thức nhiệt độ DO_bh = 14.652 - 0.41022*T + 0.0079910*T^2 - 0.000077774*T^3, suy ra %DO_bh và tính chỉ số phụ từng thông số bằng nội suy tuyến tính từng đoạn (riêng NO2N dùng hàm bậc: 100 nếu <= 0.05 mg/L, ngược lại 10) [15]. Với f_I = WQI_I / 100 (gán f_I = 1.0 nếu thiếu pH), chỉ số tổng hợp tính là f_I * (avg(WQI_IV)^2 * avg(WQI_V))^(1/3) khi đủ Nhóm IV và V (loại trừ CODMn); rút gọn thành f_I * avg(WQI_IV) nếu chỉ có Nhóm IV, f_I * avg(WQI_V) nếu chỉ có Nhóm V, và WQI_I nếu chỉ có Nhóm I. Khi thiếu nhóm (chuẩn yêu cầu >= 3 nhóm và Nhóm IV >= 3 thông số) hoặc thiếu nhiệt độ, hệ thống gắn cờ partial=true minh bạch.",
    )
    para(
        doc,
        "2) AWQI (Weighted Arithmetic WQI theo ngưỡng QCVN 08:2023/BTNMT mức B): Tính W_i = K / S_i với K = 1 / sum(1/S_i) và AWQI = sum(W_i * Q_i) trên mọi tập con khác rỗng trong 13 chỉ báo hỗ trợ [16]. Chỉ số tương đối Q_i dùng ngưỡng bất đối xứng [6.0, 8.5] quanh V_0 = 7.0 cho pH (6.0 nếu pH < 7.0, 8.5 nếu pH >= 7.0); gán Q_i = 0 khi DO >= 14.6 với DO (hoặc V_i <= V_i0 với chỉ báo khác) trước khi nội suy tỷ lệ. Điểm AWQI càng thấp nước càng sạch.",
    )
    para(
        doc,
        "3) GB 3838-2002 (Bảng 1): Đánh giá đơn yếu tố (single-factor) lấy mức xấu nhất trong các chỉ báo quan trắc để gán hạng I–V hoặc Kém hơn V [9].",
    )
    table(
        doc,
        ["Mức đánh giá", "Thang VN_WQI (cao hơn tốt hơn)", "Thang AWQI (thấp hơn tốt hơn)"],
        [
            ("Rất tốt", "91 – 100 (cấp nước sinh hoạt tốt)", "0 – 25 (nước rất sạch)"),
            ("Tốt", "76 – 90 (sinh hoạt sau xử lý)", "26 – 50 (sinh hoạt/thủy sản)"),
            ("Trung bình / Kém", "51 – 75 (tưới tiêu — Trung bình)", "51 – 75 (Kém — tưới tiêu/công nghiệp)"),
            ("Xấu / Rất kém", "26 – 50 (Xấu — giao thông thủy)", "76 – 100 (Rất kém — ô nhiễm rõ rệt)"),
            ("Kém / Không phù hợp", "10 – 25 (Kém — ô nhiễm nặng) | < 10 (Ô nhiễm rất nặng)", "> 100 (Không phù hợp — ô nhiễm nặng)"),
        ],
        [3.8, 5.9, 5.8],
        8.5,
    )
    para(doc, "Bảng 1. Thang phân mức VN_WQI (6 bậc) và AWQI (5 bậc).", center=True)
    heading(doc, "2.5. Lựa chọn công nghệ")
    table(
        doc,
        ["Thành phần", "Vai trò", "Lý do chọn"],
        [
            ("Docker Compose", "Điều phối web, API, PostgreSQL, ETL, test", "Chạy lặp lại trên một host; ánh xạ trực tiếp sang mô hình container"),
            ("Nginx 1.27", "Static web + reverse proxy", "Một cổng HTTP :8080; API và PostgreSQL không mở cổng ra host"),
            ("FastAPI + Pydantic v2", "REST API đọc & Admin", "Validation chặt, lỗi chuẩn hóa, tự sinh OpenAPI v1"),
            ("PostgreSQL 16 + SQLAlchemy", "CSDL OLTP chính + phân vùng năm", "MVCC ghi đồng thời, tương thích Amazon RDS; SQLite chỉ dùng fallback test"),
            ("Apache Parquet + PyArrow", "Data Lake nén Snappy dạng cột", "Chuẩn Hive sẵn sàng cho Athena/Spark/SageMaker; xuất tải trực tiếp"),
            ("Joblib + scikit-learn", "Dự báo CODMn 1 tuần (CNEMC)", "Tính ngoại tuyến trong ETL, không nạp mô hình theo từng request"),
            ("Leaflet + ECharts + Esri", "SPA giao diện bản đồ và biểu đồ", "Không bước build Node; nền Esri World Topo hỗ trợ nhãn Hoàng Sa/Trường Sa"),
        ],
        [3.7, 5.1, 6.7],
        8.5,
    )
    para(doc, "Bảng 2. Lựa chọn công nghệ chính trong kiến trúc nâng cấp.", center=True)

    chapter(doc, "CHƯƠNG 3. PHÂN TÍCH VÀ THIẾT KẾ KIẾN TRÚC CLOUD")
    heading(doc, "3.1. Yêu cầu hệ thống và Cloud")
    para(
        doc,
        "Kiến trúc mới yêu cầu hỗ trợ giao dịch ghi đồng thời từ Admin (upload, xóa tập dữ liệu, lưu bộ luật, đổi cấu hình mặc định) mà không khóa luồng đọc của dashboard; cô lập nhiều tập dữ liệu trong cùng schema bằng khóa dataset_id; xuất song song dữ liệu phân tích dạng cột Parquet; và kiểm soát chặt truy cập các endpoint ghi bằng token xác thực.",
    )
    heading(doc, "3.2. Kiến trúc tổng thể")
    para(
        doc,
        "Trên luồng trực tuyến, trình duyệt giao tiếp với Nginx (:8080); yêu cầu /api/ được proxy tới FastAPI (:8000 nội bộ) theo kiến trúc router → service → repository. FastAPI kết nối PostgreSQL 16 qua SQLAlchemy 2.0 Core, đánh giá chuẩn chất lượng nước động theo tham số yêu cầu và ghi/đọc phân vùng Parquet khi Admin nạp hoặc xuất dữ liệu. Luồng ETL hàng loạt (load_vn_hcmc, load_weekly) chạy qua profile etl độc lập.",
    )
    fig(doc, 2, "02_cloud_architecture", "Kiến trúc triển khai self-hosted PostgreSQL 16 + Apache Parquet; không có tài nguyên AWS đang chạy trong luồng cục bộ.")
    heading(doc, "3.3. Mô hình dịch vụ và trạng thái thành phần")
    table(
        doc,
        ["Thành phần", "Trạng thái", "Bằng chứng / cách hiểu"],
        [
            ("API, ETL, PostgreSQL 16, Parquet, SPA + Admin", "Implemented", "Mã nguồn, OpenAPI và schema hiện diện tại commit dbc0412"),
            ("Compose, pytest, ruff, smoke checks", "Verified (local Docker)", "Compose config hợp lệ; 205 pytest + ruff pass trên PG16 (22/12/2026)"),
            ("hungthinhcloud & TLS public", "Unverified", "Thiếu thông số OS, chứng chỉ, URL và log máy chủ ngoài workspace"),
            ("AWS RDS PG16, S3 Parquet, Glue/Athena, CloudFront, ECS, SageMaker", "Designed / Planned", "Có thiết kế & hướng dẫn bàn giao (docs/aws/); ROADMAP A2–A18 vẫn todo"),
            ("GitHub Actions & Load test", "Planned / Unverified", "B7 todo; không có workflow CI hay kết quả benchmark tải"),
        ],
        [4.5, 3.1, 7.9],
        8.5,
    )
    para(doc, "Bảng 3. Trạng thái xác minh các thành phần theo cấu hình và ROADMAP.", center=True)
    heading(doc, "3.4. Mạng và biên truy cập")
    para(
        doc,
        "Compose kết nối các dịch vụ trong mạng bridge mặc định: Nginx chỉ mở cổng 8080 ra host; API (:8000) và PostgreSQL 16 (:5432) chỉ lắng nghe nội bộ theo DNS service name (api, postgres) và không map cổng ra ngoài. Các chính sách firewall, security group hay chứng chỉ HTTPS thực tế nằm ngoài workspace.",
    )
    heading(doc, "3.5. Khả năng mở rộng và chịu lỗi")
    para(
        doc,
        "Việc thay SQLite bằng PostgreSQL 16 kết hợp phân vùng RANGE theo năm loại bỏ điểm nghẽn khóa ghi toàn tệp khi nhiều yêu cầu Admin và truy vấn đọc xảy ra cùng lúc, đồng thời tương thích trực tiếp với Amazon RDS PostgreSQL (Multi-AZ) và S3 + Athena ở quy mô lớn hơn. Tuy nhiên, trong cấu hình Compose hiện tại vẫn là một node đơn cho mỗi container; restart unless-stopped và healthcheck chỉ giúp tự khởi động lại tiến trình trên cùng host chứ chưa tạo HA đa vùng hay autoscaling.",
    )

    chapter(doc, "CHƯƠNG 4. HIỆN THỰC VÀ TRIỂN KHAI CLOUD")
    heading(doc, "4.1. Container và cấu hình Compose")
    table(
        doc,
        ["Service", "Cấu hình", "Dữ liệu và tiến trình"],
        [
            ("postgres", "postgres:16-alpine; :5432 nội bộ", "pg_isready mỗi 5s; volume pgdata bền vững; restart unless-stopped"),
            ("api", "target api (Python 3.11); :8000 nội bộ", "user waterdash; cap_drop ALL; no-new-privileges; depends postgres healthy; parquet :rw, ml :ro"),
            ("web", "nginx:1.27-alpine; host 8080 → :80", "web/ & nginx conf :ro; client_max_body_size 30m trên /api/; depends api healthy"),
            ("etl", "profile etl; target api", "one-shot nạp dữ liệu & xuất Parquet; mount data và ml/artifacts"),
            ("postgres-test & test", "profile test; target test", "postgres:16-alpine riêng + pytest/ruff qua WATERDASH_TEST_DATABASE_URL"),
        ],
        [2.6, 4.9, 8.0],
        8.5,
    )
    para(doc, "Bảng 4. Cấu hình các service trong Docker Compose.", center=True)
    fig(doc, 3, "03_deployment", "Sơ đồ triển khai Docker Compose với PostgreSQL 16, API, Nginx và các profile one-shot.")

    heading(doc, "4.2. Luồng dữ liệu và ETL")
    para(
        doc,
        "Hệ thống có hai pipeline ETL chạy theo lệnh qua SQLAlchemy 2.0 Core và PyArrow: (1) download_vn_hcmc.py tải gói dữ liệu Bắc TP.HCM từ Zenodo kèm kiểm tra MD5 (86b9b2659d579707ceeb73ba2ff6381d) và chống giải nén vượt thư mục (ZipSlip); load_vn_hcmc.py nạp 47 trạm, 7 chỉ báo, gắn cờ chất lượng, đặt làm tập mặc định với VN_WQI và xuất 12 phân vùng Parquet theo năm. (2) load_weekly.py nạp tập CNEMC, nội suy tuyến tính cho khoảng trống ≤ 4 tuần, chạy dự báo CODMn nếu có artifact mô hình và xuất Parquet [11]. Khi cấu hình WATERDASH_PARQUET_S3_BUCKET, lớp parquet_store.py đồng bộ tự động phân vùng lên S3 qua boto3.",
    )
    fig(doc, 4, "04_data_flow", "Luồng dữ liệu từ nguồn Zenodo/Figshare/CSV Admin qua làm sạch, chuẩn hóa đến PostgreSQL 16 và Parquet.")
    fig(doc, 5, "05_request_workflow", "Luồng xử lý request đọc chuẩn hóa và giao dịch ghi có xác thực Admin.")

    heading(doc, "4.3. API đa tiêu chuẩn, cổng Admin và lưu trữ")
    table(
        doc,
        ["Nhóm API", "Endpoint tiêu biểu", "Chức năng chính"],
        [
            ("Công khai — Hệ thống & Chuẩn", "GET /health, /config, /standards, /datasets", "Kiểm tra kết nối DB, danh mục chuẩn (VN_WQI, AWQI, GB 3838), danh mục tập dữ liệu"),
            ("Công khai — Dữ liệu & Xuất", "GET /overview, /alerts, /sites, /sites/{id}, /sites/{id}/measurements, /sites/{id}/measurements.csv, /sites/{id}/measurements.parquet, /forecasts, /imputation", "Hỗ trợ dataset_id, standard, default_temp_c, allow_partial, min_lon–max_lat; tải CSV/Parquet Snappy"),
            ("Admin (X-Admin-Token / Bearer)", "GET /admin/ping; POST /admin/cleaning/inspect, /preview, /export, /admin/datasets/ingest; DELETE /admin/datasets/{id}; GET/POST /admin/rule-sets; DELETE /admin/rule-sets/{id}; PUT /admin/config", "10 endpoint: khảo sát CSV bất kỳ (wide/long), chạy thử luật làm sạch, xuất CSV an toàn/Parquet, nạp/xóa tập dữ liệu, lưu bộ luật"),
        ],
        [3.4, 5.7, 6.4],
        8.3,
    )
    para(doc, "Bảng 5. Nhóm endpoint API v1 công khai và nhóm Admin được bảo vệ.", center=True)
    para(
        doc,
        "Ở phía giao diện, SPA bổ sung trang Quản trị (#/admin) theo quy trình 4 bước (tải và khảo sát CSV → ánh xạ cột & thiết lập luật invalid/suspect hoặc nạp preset → chạy thử kiểm tra báo cáo lỗi → tải CSV/Parquet sạch hoặc nạp trực tiếp vào PostgreSQL 16 và Parquet) và bộ chọn chuẩn/tập dữ liệu trong Cấu hình (#/settings). Bản đồ nền được chuyển từ OpenStreetMap sang Esri World Topo Map kết hợp nhãn Biển Đông và Quần đảo Hoàng Sa / Trường Sa (Việt Nam).",
    )
    fig(doc, 6, "06_database_storage", "Cấu trúc dữ liệu PostgreSQL 16 (9 bảng: 7 bảng gắn PK dataset_id và 2 bảng toàn cục, 22 phân vùng) và Hive Apache Parquet.")

    heading(doc, "4.4. Minh họa giao diện nâng cấp")
    para(
        doc,
        "Năm ảnh chụp đầu dưới đây được trích sạch từ clip demo vận hành waterdash (temp/live_demo.mp4) để minh họa các màn hình sau nâng cấp: bản đồ Việt Nam sau khi nạp dữ liệu mẫu qua Admin trên nền Esri World Topo Map, phân bố VN_WQI cho 47 trạm TP.HCM, chi tiết trạm kèm nút xuất CSV/Parquet, trang Cấu hình chuyển đổi đa chuẩn/tập dữ liệu và quy trình Admin 4 bước; hai ảnh cuối minh họa dự báo CODMn và nội suy trên tập CNEMC. Hình ảnh chỉ minh họa chức năng UI, không thay thế log kiểm chứng server sản xuất.",
    )
    ui_fig(doc, 7, "ui-overview-vn-map.png", "Trang Tổng quan hiển thị 10 trạm mẫu trên nền Esri World Topo Map với nhãn Biển Đông, Hoàng Sa và Trường Sa (Việt Nam).")
    ui_fig(doc, 8, "ui-overview-hcmc.png", "Trang Tổng quan 47 trạm phía Bắc TP.HCM (vn-hcmc-2013-2024) theo chuẩn VN_WQI kèm trích dẫn Zenodo CC-BY-4.0.")
    ui_fig(doc, 9, "ui-site-detail-vn.png", "Trang chi tiết trạm #RDN1 tại TP.HCM (2013–2024) với mức VN_WQI, chỉ báo NO2N và hai nút xuất CSV / Parquet.")
    ui_fig(doc, 10, "ui-settings-standards.png", "Trang Cấu hình chuyển đổi giữa hai tập dữ liệu (vn-hcmc-2013-2024, cnemc-weekly) và ba chuẩn (VN_WQI, AWQI, GB 3838-2002).")
    ui_fig(doc, 11, "ui-admin-wizard.png", "Trang Quản trị (#/admin) Bước 3 báo cáo chạy thử làm sạch và Bước 4 nạp trực tiếp vào PostgreSQL 16 và Parquet.")
    ui_fig(doc, 12, "ui-site-detail.jpg", "Trang chi tiết điểm quan trắc trên tập CNEMC minh họa dự báo CODMn 1 tuần.")
    ui_fig(doc, 13, "ui-imputation.jpg", "Trang đánh giá phương pháp nội suy tuyến tính trên tập CNEMC (1–4 tuần).")
    heading(doc, "4.5. Bảo mật và vận hành")
    table(
        doc,
        ["Lớp", "Cơ chế đã cấu hình / hiện thực", "Giới hạn còn lại"],
        [
            ("Container API", "USER waterdash; cap_drop ALL; no-new-privileges:true", "Chưa giới hạn CPU/RAM trong Compose"),
            ("Xác thực Admin", "secrets.compare_digest qua X-Admin-Token / Bearer; khóa mặc định (503) nếu thiếu env", "Chưa có phân quyền đa người dùng / OAuth2-Cognito"),
            ("Upload & CSV/Parquet", "Chỉ nhận .csv <= 25 MB (stream) / Nginx 30 MB; ZipSlip guard; escape công thức CSV (=,+,-,@,\\t,\\r); regex DATASET_ID_RE", "Endpoint đọc công khai vẫn mở cho mọi client"),
            ("Dữ liệu & HTTP", "SQLAlchemy tham số hóa; CORS allowlist; nosniff, SAMEORIGIN, rate limit 20 r/s", "Chưa có chứng chỉ TLS thật và log quan sát tập trung / CI workflow"),
        ],
        [3.1, 6.9, 5.5],
        8.3,
    )
    para(doc, "Bảng 6. Cơ chế bảo mật hiện có và giới hạn xác minh.", center=True)

    chapter(doc, "CHƯƠNG 5. KIỂM THỬ VÀ ĐÁNH GIÁ")
    heading(doc, "5.1. Dữ liệu và thực nghiệm mô hình")
    para(
        doc,
        "Tập dữ liệu mặc định vn-hcmc-2013-2024 (gói Zenodo 365,014 byte, MD5 86b9b2659d579707ceeb73ba2ff6381d; data_CWPI.csv MD5 f2e550396390a5f79a84250d62d6e8b2, giấy phép CC-BY-4.0) khi chạy ETL vào PostgreSQL 16 ghi nhận 47 trạm, 25,536 bản ghi (25,406 ok, 130 suspect, 0 invalid) giai đoạn 01/01/2013–01/12/2024 và 12 phân vùng Parquet theo năm. Theo VN_WQI tại 01/12/2024, có 80.9% trạm đạt từ Trung bình trở lên (6 Rất tốt, 12 Tốt, 20 Trung bình, 9 Xấu).",
    )
    para(
        doc,
        "Tập CNEMC cnemc-weekly (weekly.csv 28,632,561 byte, MD5 e5359de0f0ba74b9e684b74205b6ad97, chưa nêu giấy phép trên Figshare) khi nạp vào PostgreSQL 16 ghi nhận 149 điểm, 217,751 bản ghi (217,490 ok, 248 suspect, 13 invalid), 28,065 giá trị nội suy tuyến tính (37.0% ô trống ở khoảng ≤ 4 tuần, giảm MAE khoảng 21–28% so với LOCF theo docs/imputation.md), 149 dự báo CODMn và 13 tệp Parquet (12 phân vùng năm + imputed.parquet).",
    )
    test = metrics["test"]
    table(
        doc,
        ["Kết quả test CODMn (CNEMC)", "n", "MAE (mg/L)", "RMSE (mg/L)", "R²"],
        [
            ("Mô hình, toàn tập test", test["selected_model"]["n"], f'{test["selected_model"]["mae"]:.4f}', f'{test["selected_model"]["rmse"]:.4f}', f'{test["selected_model"]["r2"]:.4f}'),
            ("Mô hình, mẫu có baseline", test["selected_model_where_persistence_available"]["n"], f'{test["selected_model_where_persistence_available"]["mae"]:.4f}', f'{test["selected_model_where_persistence_available"]["rmse"]:.4f}', f'{test["selected_model_where_persistence_available"]["r2"]:.4f}'),
            ("Persistence baseline", test["persistence_baseline"]["n"], f'{test["persistence_baseline"]["mae"]:.4f}', f'{test["persistence_baseline"]["rmse"]:.4f}', f'{test["persistence_baseline"]["r2"]:.4f}'),
        ],
        [5.5, 1.5, 2.7, 2.8, 1.8],
        8.5,
    )
    para(doc, "Bảng 7. Kết quả mô hình CODMn trong ml/artifacts/metrics.json (đánh giá offline trên tập lịch sử).", center=True)

    heading(doc, "5.2. Kết quả kiểm thử phần mềm và triển khai cục bộ")
    para(
        doc,
        "Tại ngày 22/12/2026, nhóm chạy kiểm tra toàn bộ stack bằng Docker Compose cùng container postgres:16-alpine thật: docker compose config --quiet hợp lệ; ruff check backend tests/backend đạt (All checks passed); pytest -q đạt 205 passed (0 failed, 5 warnings deprecation, 10.13s). Khởi chạy stack thực tế qua HTTP :8080 xác nhận /api/v1/health trả PostgreSQL ok, /api/v1/config trả database_backend=postgresql và parquet_enabled=true, /api/v1/dataset xác nhận Zenodo DOI và parquet_available=true, /api/v1/overview xác nhận 47 trạm và 80.9% đạt chuẩn VN_WQI, còn /api/v1/admin/ping chặn 401 khi thiếu token và trả 200 khi hợp lệ.",
    )
    table(
        doc,
        ["Hạng mục", "Bằng chứng thực nghiệm (22/12/2026)", "Kết luận"],
        [
            ("Compose & Lint", "docker compose config --quiet; ruff check backend tests/backend", "Hợp lệ, All checks passed"),
            ("Pytest trên PG16", "docker compose --profile test run --rm test pytest -q", "205 passed, 0 failed (10.13s)"),
            ("ETL HCMC & CNEMC", "load_vn_hcmc --download; load_weekly", "47 trạm (12 Parquet) & 149 trạm (13 Parquet) nạp thành công"),
            ("Smoke API & Auth", "GET /health, /config, /overview, /dataset, /admin/ping", "PostgreSQL active, VN_WQI 80.9%, Parquet ready, Admin 401/200"),
            ("Server thật & Tải", "Không có log server, HTTPS công khai hay load test trong repo", "hungthinhcloud, latency, CPU/RAM, chi phí vẫn Unverified"),
        ],
        [3.3, 6.2, 6.0],
        8.4,
    )
    para(doc, "Bảng 8. Bằng chứng kiểm thử và vận hành tại workspace (22/12/2026).", center=True)

    heading(doc, "5.3. Đánh giá kiến trúc trước và sau nâng cấp")
    table(
        doc,
        ["Tiêu chí", "Kiến trúc cũ (SQLite)", "Kiến trúc hiện tại (PostgreSQL 16 + Parquet)"],
        [
            ("Ghi đồng thời", "Khóa toàn file khi ETL; API chỉ đọc", "MVCC mức dòng + Connection Pool; Admin CRUD song song dashboard"),
            ("Mở rộng thời gian", "1 tệp đơn SQLite", "PARTITION BY RANGE (date) (22 phân vùng) + Hive Parquet nén Snappy"),
            ("Tiêu chuẩn & Dữ liệu", "1 bộ CNEMC + GB 3838-2002", "Đa tập dữ liệu; mặc định HCMC CC-BY-4.0; VN_WQI + AWQI + GB 3838"),
            ("Khả năng phân tích", "Chỉ xuất CSV từng trạm", "Xuất CSV & Snappy Parquet; sẵn sàng cho Glue/Athena qua S3"),
        ],
        [3.3, 5.2, 7.0],
        8.3,
    )
    para(doc, "Bảng 9. So sánh kiến trúc lưu trữ và chức năng trước và sau nâng cấp.", center=True)
    para(
        doc,
        "Hạn chế còn lại: bản triển khai cục bộ vẫn chạy trên một host đơn không có HA tự động hoặc backup PostgreSQL tự động; chưa có xác thực người dùng cuối/RBAC ngoài một shared Admin token; chưa có CI workflow và kết quả đo tải.",
    )

    chapter(doc, "CHƯƠNG 6. KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN")
    heading(doc, "6.1. Kết luận")
    para(
        doc,
        "Phiên bản nâng cấp của waterdash hoàn thiện chuyển đổi từ SQLite đơn lẻ sang kiến trúc lai PostgreSQL 16 (phân vùng theo năm) kết hợp Hive-partitioned Apache Parquet, bổ sung hai chuẩn Việt Nam (VN_WQI theo QĐ 1460/QĐ-TCMT và AWQI theo QCVN 08:2023/BTNMT) cùng bộ dữ liệu Bắc TP.HCM 2013–2024 và cổng Admin CSV 4 bước có bảo vệ token. Toàn bộ 205 bài kiểm thử pytest và ruff trên Docker PostgreSQL 16 đều đạt; các phần AWS RDS/Glue/Athena/CloudFront tiếp tục giữ đúng trạng thái thiết kế.",
    )
    heading(doc, "6.2. Hướng phát triển")
    for x in [
        "Ghi nhận cấu hình OS, domain, firewall, chứng chỉ HTTPS và log triển khai nếu vận hành công khai trên máy chủ.",
        "Bổ sung quản lý nhiều tài khoản/vai trò (JWT hoặc Cognito) thay cho token dùng chung và xác nhận giấy phép CNEMC trước phát hành rộng rãi.",
        "Thiết lập GitHub Actions (B7) chạy tự động ruff, pytest trên PG16 và quét bảo mật theo từng Pull Request.",
        "Xây dựng sao lưu pg_dump / WAL kết hợp diễn tập khôi phục dữ liệu (restore drill) cùng Parquet snapshot trên S3.",
        "Đo kiểm hiệu năng tải lặp lại (p95 latency, throughput, error rate) để định cỡ tài nguyên trước khi hiện thực hóa hạ tầng AWS.",
    ]:
        p = doc.add_paragraph(style="List Number")
        p.paragraph_format.left_indent = Cm(0.65)
        p.add_run(x)

    chapter(doc, "TÀI LIỆU THAM KHẢO")
    refs = [
        (1, "P. Mell and T. Grance, “The NIST Definition of Cloud Computing,” NIST SP 800-145, 2011.", "https://doi.org/10.6028/NIST.SP.800-145"),
        (2, "Docker, “Multi-stage builds,” Docker Docs.", "https://docs.docker.com/build/building/multi-stage/"),
        (3, "Docker, “Networking in Compose,” Docker Docs.", "https://docs.docker.com/compose/how-tos/networking/"),
        (4, "NGINX, “Module ngx_http_proxy_module,” official documentation.", "https://nginx.org/en/docs/http/ngx_http_proxy_module.html"),
        (5, "NGINX, “Module ngx_http_limit_req_module,” official documentation.", "https://nginx.org/en/docs/http/ngx_http_limit_req_module.html"),
        (6, "Docker, “Control startup and shutdown order in Compose,” Docker Docs.", "https://docs.docker.com/compose/how-tos/startup-order/"),
        (7, "Python Software Foundation, “sqlite3 — DB-API 2.0 interface for SQLite databases.”", "https://docs.python.org/3/library/sqlite3.html"),
        (8, "Lin, J. et al., “A water quality dataset in China,” figshare Dataset, 2023, v2.", "https://doi.org/10.6084/m9.figshare.22584742.v2"),
        (9, "Ministry of Ecology and Environment of PRC, GB 3838-2002, Table 1 and clause 5.1.", "https://www.mee.gov.cn/ywgz/fgbz/bz/bzwb/shjbh/shjzlbz/200206/W020061027509896672057.pdf"),
        (10, "FastAPI, “FastAPI in Containers — Docker,” official documentation.", "https://fastapi.tiangolo.com/deployment/docker/"),
        (11, "Nhóm waterdash, mã nguồn và tài liệu workspace tại commit dbc0412 (AGENTS.md, deploy/, backend/, ml/, web/, docs/); khảo sát ngày 22/12/2026.", None),
        (12, "PostgreSQL Global Development Group, “PostgreSQL 16 Documentation — Table Partitioning.”", "https://www.postgresql.org/docs/16/ddl-partitioning.html"),
        (13, "SQLAlchemy Authors, “SQLAlchemy 2.0 Documentation & psycopg v3 Dialect.”", "https://docs.sqlalchemy.org/en/20/"),
        (14, "Apache Software Foundation, “Apache Parquet & PyArrow Documentation.”", "https://arrow.apache.org/docs/python/parquet.html"),
        (15, "Tổng cục Môi trường (VN), Quyết định 1460/QĐ-TCMT (12/11/2019) về Hướng dẫn kỹ thuật tính toán và công bố chỉ số chất lượng nước (VN_WQI).", None),
        (16, "Bộ Tài nguyên và Môi trường (VN), QCVN 08:2023/BTNMT — Quy chuẩn kỹ thuật quốc gia về chất lượng nước mặt.", None),
        (17, "Pham, T. L. et al. (2026), “Water quality monitoring data (2013–2024) for the industrial river–canal network of northern Ho Chi Minh City, Vietnam (BREM),” Zenodo (CC-BY-4.0).", "https://doi.org/10.5281/zenodo.23800911"),
    ]
    for n, text, url in refs:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.first_line_indent = Cm(-0.8)
        p.paragraph_format.space_after = Pt(4)
        font(p.add_run(f"[{n}] "), 10, color=NAVY)
        p.add_run(text)
        if url:
            font(p.add_run(" " + url), 9, color=BLUE)

    doc.add_page_break()
    heading(doc, "PHỤ LỤC A. PHƯƠNG ÁN AWS Ở TRẠNG THÁI THIẾT KẾ", 1)
    para(
        doc,
        "Thư mục docs/aws (gồm rds-parquet-migration.md và handoff-deploy-guide.md) bổ sung thiết kế Cloud-Native Hybrid cho kiến trúc AWS mục tiêu: Amazon RDS PostgreSQL 16 (db.t4g.micro, Secrets Manager quản lý mật khẩu và WATERDASH_ADMIN_TOKEN, Security Group cổng 5432), đồng bộ Hive Apache Parquet lên Amazon S3 kèm AWS Glue Data Catalog + Amazon Athena EXTERNAL TABLE (MSCK REPAIR TABLE), và phân nhánh CloudFront /api/v1/admin/* với Managed-CachingDisabled và Managed-AllViewerExceptHostHeader.",
    )
    para(
        doc,
        "ROADMAP vẫn đánh dấu A2–A18 ở trạng thái todo; chưa có mã Terraform hay log AWS trong workspace. Toàn bộ thiết kế và ước tính trong Phụ lục A được giữ ở trạng thái Designed / Planned, tách biệt với kiểm thử cục bộ.",
    )

    dest = OUT / "Cloud_Computing_Final_Report.docx"
    doc.save(dest)
    print(dest)


if __name__ == "__main__":
    build()
