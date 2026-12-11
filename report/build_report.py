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

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report"
FIG = OUT / "diagrams"
FIG.mkdir(exist_ok=True)
NAVY, BLUE, TEAL = "14324A", "1F6A8A", "2A8C82"


def box(ax, x, y, w, h, title, detail="", color="#EAF2F5", edge="#1F6A8A"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=.012,rounding_size=.02",
                                facecolor=color, edgecolor=edge, linewidth=1.3))
    ax.text(x+w/2, y+h*.65, title, ha="center", va="center", fontsize=9, weight="bold", color="#14324A")
    if detail:
        ax.text(x+w/2, y+h*.30, detail, ha="center", va="center", fontsize=7.2, color="#354B58")


def arr(ax, a, b, label="", color="#55717D", rad=0):
    if not color.startswith("#"):
        color = f"#{color}"
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=12, linewidth=1.25,
                                 color=color, connectionstyle=f"arc3,rad={rad}"))
    if label:
        ax.text((a[0]+b[0])/2, (a[1]+b[1])/2+.025, label, ha="center", va="center", fontsize=7,
                color="#354B58", bbox={"facecolor":"white","edgecolor":"none","alpha":.9,"pad":1})


def diagram(name, items, edges, note=""):
    fig, ax = plt.subplots(figsize=(11.5, 4.8))
    ax.set(xlim=(0,1), ylim=(0,1)); ax.axis("off")
    for item in items: box(ax,*item)
    for edge in edges: arr(ax,*edge)
    if note: ax.text(.5,.045,note,ha="center",fontsize=8,color="#7A4B3C")
    fig.tight_layout(pad=.25)
    fig.savefig(FIG/f"{name}.png",dpi=260,bbox_inches="tight",facecolor="white")
    fig.savefig(FIG/f"{name}.svg",bbox_inches="tight",facecolor="white")
    plt.close(fig)


diagram("01_system_overview",[
 (.02,.40,.15,.20,"Người dùng","Trình duyệt", "#F5F7F8"),
 (.22,.40,.18,.20,"Frontend tĩnh","HTML · CSS · JS\nLeaflet · ECharts", "#E5F3F1", "#2A8C82"),
 (.46,.40,.18,.20,"Nginx","static + proxy /api", "#E5F3F1", "#2A8C82"),
 (.70,.40,.18,.20,"FastAPI","REST API v1", "#E7EEF8", "#496B9B"),
 (.70,.08,.18,.18,"SQLite","CSDL dẫn xuất, read-only", "#F5F1E7", "#A48544"),
 (.35,.08,.20,.18,"ETL ngoại tuyến","clean · impute · forecast", "#F4ECF7", "#82618B"),
 (.06,.08,.17,.18,"Figshare","weekly.csv", "#F5F7F8"),
],[( (.17,.50),(.22,.50),"web"),((.40,.50),(.46,.50),"tệp tĩnh"),((.64,.50),(.70,.50),"GET /api/v1"),
 ((.79,.40),(.79,.26),"SELECT"),((.25,.17),(.35,.17),"tải + MD5","#82618B"),
 ((.55,.17),(.70,.17),"ghi DB","#82618B"),((.70,.43),(.64,.43),"JSON / CSV",TEAL,.25),
 ((.46,.44),(.40,.44),"web response",TEAL,.25),((.22,.44),(.17,.44),"page",TEAL,.25)])

diagram("02_cloud_architecture",[
 (.10,.58,.22,.18,"Nginx container","host :8080 → :80\nstatic + proxy", "#E5F3F1", "#2A8C82"),
 (.41,.58,.22,.18,"API container","Uvicorn :8000\nnon-root · healthcheck", "#E7EEF8", "#496B9B"),
 (.71,.58,.20,.18,"SQLite file","/data/...sqlite3\nAPI mount :ro", "#F5F1E7", "#A48544"),
 (.12,.24,.21,.18,"ETL one-shot","profile etl\nchạy thủ công", "#F4ECF7", "#82618B"),
 (.42,.24,.20,.18,"Host files","CSV + model artifact", "#F5F7F8"),
 (.72,.24,.19,.18,"Compose bridge","DNS service name\nweb → api", "#EEF2F3", "#7A8B93"),
],[( (.32,.67),(.41,.67),"HTTP nội bộ"),((.63,.67),(.71,.67),"SQL đọc"),((.33,.33),(.42,.33),"input"),
 ((.62,.34),(.77,.58),"tạo DB mới"),((.52,.42),(.52,.58),"mount")],
"Một host do nhóm quản lý; chưa thấy VPC/subnet, load balancer, autoscaling hoặc dịch vụ AWS trong deployment config.")

diagram("03_deployment",[
 (.02,.42,.16,.19,"Docker host","OS / CPU / RAM\nchưa được ghi nhận", "#F5F7F8"),
 (.25,.62,.19,.18,"web service","nginx:1.27-alpine\nport 80", "#E5F3F1", "#2A8C82"),
 (.25,.31,.19,.18,"api service","Python 3.11\nport 8000 nội bộ", "#E7EEF8", "#496B9B"),
 (.54,.62,.18,.18,"web bind mount","web/ + nginx conf\nread-only", "#F5F7F8"),
 (.54,.31,.18,.18,"data/model mount","read-only cho API", "#F5F1E7", "#A48544"),
 (.82,.44,.15,.19,"Client","HTTP :8080\nTLS chưa bật mặc định", "#F5F7F8"),
],[( (.18,.53),(.25,.70),"Compose"),((.18,.49),(.25,.40),"Compose"),((.44,.70),(.54,.70),"volume :ro"),
 ((.44,.40),(.54,.40),"volume :ro"),((.44,.39),(.44,.62),"healthy"),((.72,.70),(.82,.58),"80 → 8080"),
 ((.44,.67),(.82,.51),"proxy /api", "#2A8C82",-.12)],
"ETL và test là profile theo lệnh, không phải tiến trình luôn chạy.")

diagram("04_data_flow",[
 (.02,.59,.16,.22,"Nguồn","Figshare CSV", "#F5F7F8"),(.21,.59,.16,.22,"Tải","checksum MD5", "#EEF2F3", "#7A8B93"),
 (.40,.59,.16,.22,"ETL","validate + clean", "#EAF2F5"),(.59,.59,.17,.22,"Biến đổi","impute + forecast*", "#F4ECF7", "#82618B"),
 (.80,.59,.17,.22,"Lưu / phục vụ","SQLite → API", "#F5F1E7", "#A48544"),
 (.12,.14,.18,.19,"Browser","GET /api/v1", "#F5F7F8"),(.41,.14,.18,.19,"Nginx","rate limit + proxy", "#E5F3F1", "#2A8C82"),
 (.71,.14,.18,.19,"FastAPI","service → repo → DB", "#E7EEF8", "#496B9B"),
],[( (.18,.70),(.21,.70),""),((.37,.70),(.40,.70),""),((.56,.70),(.59,.70),""),((.76,.70),(.80,.70),""),
 ((.30,.235),(.41,.235),"request"),((.59,.235),(.71,.235),"forward"),((.80,.59),(.80,.33),"query"),
 ((.71,.20),(.59,.20),"response",TEAL),((.41,.20),(.30,.20),"JSON / CSV",TEAL)],
"* Dự báo chỉ được tính khi artifact mô hình hiện diện; không chạy trong request.")

diagram("05_request_workflow",[
 (.02,.59,.17,.22,"1 · Request","GET /api/v1\nvalidate", "#F5F7F8"),(.21,.59,.17,.22,"2 · Nginx","rate limit\nroute /api", "#E5F3F1", "#2A8C82"),
 (.41,.59,.17,.22,"3 · FastAPI","router → service\n→ repository", "#E7EEF8", "#496B9B"),(.61,.59,.17,.22,"4 · SQLite","mode=ro\nparameterized SQL", "#F5F1E7", "#A48544"),
 (.81,.59,.17,.22,"5 · Response","Pydantic JSON\nCSV / error", "#EAF2F5"),
],[( (.19,.70),(.21,.70),""),((.38,.70),(.41,.70),""),((.58,.70),(.61,.70),""),((.78,.70),(.81,.70),"")],
"Luồng ngoại tuyến: fetch → validate → clean → impute bounded gaps → forecast (nếu model) → ghi DB tạm → os.replace.")

diagram("06_database_storage",[
 (.03,.57,.19,.22,"weekly.csv","raw input\nchecksum verified", "#F5F7F8"),
 (.33,.71,.24,.18,"measurements","giá trị thật + raw_value\nquality_flag", "#EAF2F5"),
 (.33,.43,.24,.18,"imputed_values","giá trị riêng\nmethod, gap_weeks", "#F4ECF7", "#82618B"),
 (.33,.15,.24,.18,"forecasts + metadata","CODMn nếu có model\nETL metadata", "#E7EEF8", "#496B9B"),
 (.70,.44,.25,.22,"SQLite file","database dẫn xuất\nAPI read-only", "#F5F1E7", "#A48544"),
 (.70,.14,.25,.18,"Bind mount","API :ro\nETL writable", "#EEF2F3", "#7A8B93"),
],[( (.22,.68),(.33,.80),"parse"),((.57,.80),(.70,.58),"write"),((.57,.52),(.70,.53),"write"),
 ((.57,.24),(.70,.48),"write"),((.825,.44),(.825,.32),"host file")])


def font(run, size=12, bold=None, italic=None, color=None):
    run.font.name = "Times New Roman"; run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Times New Roman")
    run.font.size = Pt(size)
    if bold is not None: run.bold = bold
    if italic is not None: run.italic = italic
    if color: run.font.color.rgb = RGBColor.from_string(color)


def field(p, instr):
    r=p.add_run(); a=OxmlElement("w:fldChar"); a.set(qn("w:fldCharType"),"begin")
    b=OxmlElement("w:instrText"); b.set(qn("xml:space"),"preserve"); b.text=instr
    c=OxmlElement("w:fldChar"); c.set(qn("w:fldCharType"),"separate")
    t=OxmlElement("w:t"); t.text="Cập nhật khi mở bằng Word"
    d=OxmlElement("w:fldChar"); d.set(qn("w:fldCharType"),"end")
    for x in [a,b,c,t,d]: r._r.append(x)


def para(doc, text="", bold_prefix=None, style=None, center=False):
    p=doc.add_paragraph(style=style or "Normal")
    if center: p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    if bold_prefix and text.startswith(bold_prefix): font(p.add_run(bold_prefix),bold=True,color=NAVY); p.add_run(text[len(bold_prefix):])
    else: p.add_run(text)
    return p


def index_line(doc, label, page):
    p=doc.add_paragraph()
    p.paragraph_format.first_line_indent=Cm(0)
    p.paragraph_format.left_indent=Cm(0)
    p.paragraph_format.space_after=Pt(4)
    p.paragraph_format.tab_stops.add_tab_stop(Cm(15.1),WD_TAB_ALIGNMENT.RIGHT,WD_TAB_LEADER.DOTS)
    p.add_run(label); p.add_run(f"\t{page}")
    return p


def heading(doc,text,level=2):
    p=doc.add_heading(text,level=level); p.paragraph_format.keep_with_next=True; return p


def table(doc,headers,rows,widths=None,size=9):
    t=doc.add_table(rows=1,cols=len(headers)); t.style="Table Grid"; t.alignment=WD_TABLE_ALIGNMENT.CENTER; t.autofit=False
    for i,s in enumerate(headers):
        c=t.rows[0].cells[i]; sh=OxmlElement("w:shd"); sh.set(qn("w:fill"),NAVY); c._tc.get_or_add_tcPr().append(sh)
        p=c.paragraphs[0]; p.alignment=WD_ALIGN_PARAGRAPH.CENTER; font(p.add_run(s),size,bold=True,color="FFFFFF")
    repeat=OxmlElement("w:tblHeader"); repeat.set(qn("w:val"),"true"); t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for ri,row in enumerate(rows):
        cells=t.add_row().cells
        for i,v in enumerate(row):
            c=cells[i]; c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if ri%2:
                sh=OxmlElement("w:shd"); sh.set(qn("w:fill"),"F2F6F8"); c._tc.get_or_add_tcPr().append(sh)
            p=c.paragraphs[0]; p.paragraph_format.space_after=Pt(0); p.paragraph_format.line_spacing=1.0; p.add_run(str(v))
            for r in p.runs: font(r,size)
    if widths:
        for row in t.rows:
            for i,w in enumerate(widths): row.cells[i].width=Cm(w)
    doc.add_paragraph().paragraph_format.space_after=Pt(0)
    return t


def fig(doc,n,name,caption):
    p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.keep_together=True
    p.add_run().add_picture(str(FIG/f"{name}.png"),width=Inches(6.08))
    p=doc.add_paragraph(style="Caption"); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    font(p.add_run(f"Hình {n}. {caption}"),10,italic=True,color=NAVY)
    p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    font(p.add_run("Nguồn: Nhóm thực hiện, dựng từ cấu hình và mã nguồn trong workspace."),9,italic=True,color="5F6B73")


def chapter(doc,title):
    doc.add_page_break(); heading(doc,title,1)


def build():
    metrics=json.loads((ROOT/"ml/artifacts/metrics.json").read_text(encoding="utf-8"))
    doc=Document(); s=doc.sections[0]; s.page_width=Cm(21); s.page_height=Cm(29.7)
    s.top_margin=Cm(2.5); s.bottom_margin=Cm(2.5); s.left_margin=Cm(2.8); s.right_margin=Cm(2.5)
    s.header_distance=Cm(1.1); s.footer_distance=Cm(1.2); s.different_first_page_header_footer=True
    normal=doc.styles["Normal"]; normal.font.name="Times New Roman"; normal._element.rPr.rFonts.set(qn("w:eastAsia"),"Times New Roman")
    normal.font.size=Pt(12); normal.paragraph_format.line_spacing=1.18; normal.paragraph_format.space_after=Pt(6); normal.paragraph_format.first_line_indent=Cm(.8)
    for name,size,color in [("Heading 1",16,NAVY),("Heading 2",13,BLUE),("Heading 3",12,NAVY)]:
        st=doc.styles[name]; st.font.name="Times New Roman"; st._element.rPr.rFonts.set(qn("w:eastAsia"),"Times New Roman")
        st.font.size=Pt(size); st.font.bold=True; st.font.color.rgb=RGBColor.from_string(color)
    doc.styles["Caption"].font.name="Times New Roman"; doc.styles["Caption"]._element.rPr.rFonts.set(qn("w:eastAsia"),"Times New Roman"); doc.styles["Caption"].font.size=Pt(10)
    doc.core_properties.title="Báo cáo bài tập lớn Điện toán đám mây — waterdash"; doc.core_properties.author="Nhóm thực hiện"
    logo=ROOT/"web/assets/hcmut-logo.png"
    h=s.header.paragraphs[0]
    if logo.exists(): h.add_run().add_picture(str(logo),height=Cm(.55))
    font(h.add_run("   Trường Đại học Bách khoa – ĐHQG TP.HCM  |  Khoa KH&KT Máy tính"),8,bold=True,color=NAVY)
    f=s.footer.paragraphs[0]; f.alignment=WD_ALIGN_PARAGRAPH.RIGHT; font(f.add_run("Điện toán đám mây  ·  Trang "),9,color="5F6B73"); field(f,"PAGE")

    # Cover page, based on the supplied HCMUT sample conventions.
    for text,size in [("ĐẠI HỌC QUỐC GIA THÀNH PHỐ HỒ CHÍ MINH",14),("TRƯỜNG ĐẠI HỌC BÁCH KHOA",14),("KHOA KHOA HỌC VÀ KỸ THUẬT MÁY TÍNH",13)]:
        para(doc,text,center=True).runs[0].font.size=Pt(size); doc.paragraphs[-1].runs[0].bold=True
    doc.add_paragraph()
    p=para(doc,center=True)
    if logo.exists(): p.add_run().add_picture(str(logo),width=Cm(3.6))
    for _ in range(2): doc.add_paragraph()
    p=para(doc,"BÁO CÁO BÀI TẬP LỚN",center=True); font(p.runs[0],22,True,color=NAVY)
    p=para(doc,"ĐIỆN TOÁN ĐÁM MÂY (CLOUD COMPUTING)",center=True); font(p.runs[0],16,True,color=BLUE)
    p=para(doc,"HỆ THỐNG GIÁM SÁT, NỘI SUY VÀ DỰ BÁO\nCHẤT LƯỢNG NƯỚC WATERDASH",center=True); font(p.runs[0],16,True,color=NAVY)
    p=para(doc,"Phân tích kiến trúc Cloud, triển khai container và vận hành dịch vụ",center=True); font(p.runs[0],11,italic=True,color="5F6B73")
    doc.add_paragraph()
    table(doc,["STT","Họ và tên","MSSV"],[("1","Đỗ Đăng Khoa","2311581"),("2","Lê Hoàng Tân","2313050"),("3","Nguyễn Hưng Thịnh","2313287"),("4","Đoàn Mạnh Tất","2313074")],[2,8,4],11)
    para(doc,"Giảng viên hướng dẫn: TS. Nguyễn Quang Hùng",center=True).runs[0].bold=True
    para(doc,"Lớp: [bổ sung]     Học kỳ, năm học: [bổ sung]",center=True)
    para(doc,"[Địa điểm thực hiện] · [Năm học]",center=True)

    doc.add_page_break(); heading(doc,"LỜI CẢM ƠN",1)
    para(doc,"Nhóm thực hiện xin chân thành cảm ơn TS. Nguyễn Quang Hùng đã hướng dẫn và góp ý trong quá trình thực hiện bài tập lớn môn Điện toán đám mây. Những kiến thức về kiến trúc dịch vụ, đóng gói ứng dụng và tổ chức vận hành giúp nhóm định hình waterdash theo hướng có thể triển khai, kiểm tra và trình bày được.")
    para(doc,"Nhóm cảm ơn các thành viên đã phối hợp xây dựng pipeline dữ liệu, dịch vụ API, giao diện web và cấu hình Docker. Báo cáo được tổng hợp từ mã nguồn, tài liệu, cấu hình và hiện vật thực nghiệm có trong workspace tại ngày 11/12/2026; những phần chưa có bằng chứng vận hành được đánh dấu riêng.")
    para(doc,"Nhóm kính mong nhận được góp ý của giảng viên để tiếp tục hoàn thiện hệ thống và báo cáo.")
    para(doc,"Nhóm thực hiện",center=True).alignment=WD_ALIGN_PARAGRAPH.RIGHT

    doc.add_page_break(); heading(doc,"MỤC LỤC",1)
    for label,page in [("Lời cảm ơn",2),("Danh mục hình",4),("Danh mục bảng",5),("Danh mục từ viết tắt",6),
        ("Chương 1. Giới thiệu đề tài",7),("Chương 2. Cơ sở lý thuyết và công nghệ",9),
        ("Chương 3. Phân tích và thiết kế kiến trúc Cloud",10),("Chương 4. Hiện thực và triển khai Cloud",12),
        ("Chương 5. Kiểm thử và đánh giá",15),("Chương 6. Kết luận và hướng phát triển",17),
        ("Tài liệu tham khảo",18),("Phụ lục A. Phương án AWS ở trạng thái thiết kế",18)]: index_line(doc,label,page)
    doc.add_page_break(); heading(doc,"DANH MỤC HÌNH",1)
    for label,page in [("Hình 1. Sơ đồ tổng quan hệ thống waterdash",8),("Hình 2. Kiến trúc triển khai self-hosted",10),
        ("Hình 3. Sơ đồ triển khai Docker Compose",12),("Hình 4. Luồng dữ liệu nguồn đến người dùng",13),
        ("Hình 5. Luồng request và ETL",13),("Hình 6. Kiến trúc dữ liệu và lưu trữ",14)]: index_line(doc,label,page)
    doc.add_page_break(); heading(doc,"DANH MỤC BẢNG",1)
    for label,page in [("Bảng 1. Trạng thái xác minh thành phần",11),("Bảng 2. Cấu hình service Docker",12),
        ("Bảng 3. Bảo mật đã kiểm chứng",14),("Bảng 4. Kết quả đánh giá mô hình CODMn",15),
        ("Bảng 5. Bằng chứng kiểm thử và vận hành",16)]: index_line(doc,label,page)
    doc.add_page_break(); heading(doc,"DANH MỤC TỪ VIẾT TẮT",1)
    table(doc,["Từ viết tắt","Ý nghĩa"],[("API","Application Programming Interface"),("CI/CD","Continuous Integration / Continuous Delivery"),("CSV","Comma-Separated Values"),("ETL","Extract, Transform, Load"),("ML","Machine Learning"),("SPA","Single-Page Application"),("TLS","Transport Layer Security"),("WQI","Water Quality Index; dataset không có cột WQI")],[4,11],10)

    chapter(doc,"CHƯƠNG 1. GIỚI THIỆU ĐỀ TÀI")
    heading(doc,"1.1. Bối cảnh và vấn đề")
    para(doc,"Dữ liệu chất lượng nước được ghi nhận theo điểm quan trắc và tuần, nhưng tồn tại khoảng trống thời gian, giá trị cần gắn cờ chất lượng và nhu cầu tra cứu lịch sử. Waterdash chuẩn hóa dữ liệu nguồn, lưu trữ dạng có thể truy vấn, cung cấp API đọc cho dashboard và bổ sung nội suy các khoảng thiếu ngắn cùng dự báo CODMn trước một tuần.")
    para(doc,"Trọng tâm Điện toán đám mây là cách chia tách giao diện, reverse proxy, API và dữ liệu; đóng gói tiến trình thành container; cấu hình mạng nội bộ, health check, mount dữ liệu và cập nhật dữ liệu dẫn xuất. Hệ thống dùng Docker Compose trên máy chủ do nhóm quản lý. Workspace không xác nhận nhà cung cấp IaaS, cấu hình máy chủ hay dịch vụ cloud công cộng đang chạy.")
    heading(doc,"1.2. Mục tiêu và phạm vi")
    para(doc,"Mục tiêu là xây dựng dashboard đọc dữ liệu qua API, triển khai lặp lại bằng Compose, xử lý dữ liệu ngoại tuyến và phục vụ API theo hướng chỉ đọc. Dataset gồm 149 điểm CNEMC, 29/10/2007–24/12/2018 và bốn chỉ báo CODMn, NH4N, DO, pH [8], [11]. Không có cột WQI, tỉnh hoặc lưu vực.")
    para(doc,"Phạm vi Cloud gồm containerization, một máy chủ, mạng Compose, lưu trữ bind mount, reverse proxy, health check và cấu hình bảo mật. CPU/RAM server, tải đồng thời, độ trễ, throughput, availability, chi phí thực tế, TLS đang chạy, CI/CD và triển khai AWS không có bằng chứng trong workspace.")
    heading(doc,"1.3. Phương pháp khảo sát")
    para(doc,"Nhóm đối chiếu tài liệu với Compose, Dockerfile, nginx, backend/ETL, pipeline ML, schema SQLite, frontend, OpenAPI, bộ kiểm thử và hiện vật dữ liệu. Kết luận được gắn trạng thái Implemented, Configured, Designed, Planned hoặc Unverified. Số liệu ML lấy từ metrics.json hiện có; đó không phải benchmark tải Cloud.")
    heading(doc,"1.4. Cấu trúc báo cáo")
    para(doc,"Chương 2 trình bày khái niệm Cloud liên quan. Chương 3 phân tích kiến trúc và ranh giới triển khai. Chương 4 mô tả hiện thực, luồng dữ liệu, bảo mật và vận hành. Chương 5 đánh giá bằng chứng dữ liệu, mô hình và cấu hình. Chương 6 tổng kết, nêu giới hạn và hướng phát triển.")
    fig(doc,1,"01_system_overview","Sơ đồ tổng quan hệ thống, gồm người dùng, frontend, nginx, API, SQLite, ETL và nguồn dữ liệu.")

    chapter(doc,"CHƯƠNG 2. CƠ SỞ LÝ THUYẾT VÀ CÔNG NGHỆ")
    heading(doc,"2.1. Cloud Computing và mô hình triển khai")
    para(doc,"NIST mô tả Cloud Computing là truy cập mạng theo nhu cầu tới tập tài nguyên có thể cấu hình, được cấp phát và thu hồi nhanh [1]. Waterdash dùng Docker Compose để quản lý container trên một máy chủ self-hosted. Đây là triển khai ứng dụng container trên hạ tầng nhóm quản lý; không có bằng chứng về IaaS/PaaS công cộng trong môi trường hiện tại, nên báo cáo không gọi đây là triển khai AWS.")
    heading(doc,"2.2. Container và điều phối dịch vụ")
    para(doc,"Container đóng gói tiến trình và thư viện trong môi trường cô lập. Dockerfile dùng chung stage Python nền, rồi tách target test, api và ml. Multi-stage build cho phép tạo ảnh theo mục đích từ một file cấu hình [2]. Compose khai báo service, mạng và ràng buộc khởi động trong YAML; mạng mặc định hỗ trợ phân giải service theo tên [3].")
    heading(doc,"2.3. Reverse proxy, giới hạn tốc độ và health check")
    para(doc,"Nginx phục vụ web tĩnh và chuyển tiếp /api/ đến FastAPI. Module proxy hỗ trợ chuyển request tới upstream [4]. Cấu hình limit_req dùng khóa địa chỉ client với tốc độ 20 request/giây, burst 40 và nodelay [5]. Đây là thông số trong file cấu hình, không phải kết quả tải đã đo. Compose có thể đợi dependency healthy khi depends_on dùng service_healthy [6]; ở đây web phụ thuộc health check của API.")
    heading(doc,"2.4. API và lưu trữ")
    para(doc,"FastAPI cung cấp REST API với schema Pydantic và OpenAPI [10], [11]. API mở SQLite bằng URI mode=ro, chế độ kết nối từ chối cập nhật dữ liệu [7]. ETL tạo database dẫn xuất mới; các request đọc không thay đổi trạng thái lưu trữ.")
    heading(doc,"2.5. Lựa chọn công nghệ")
    table(doc,["Thành phần","Vai trò","Lý do"],[("Docker Compose","Quản lý web/API/job ETL/test","Một host, ít dịch vụ, dễ dựng lại"),("Nginx","Static web + reverse proxy","Một điểm vào HTTP; API không publish host port"),("FastAPI","REST API đọc","Schema, validation và OpenAPI"),("SQLite","Kho dẫn xuất","Không cần DB server, API read-only"),("Joblib / scikit-learn","Dự báo CODMn","Tính offline trong ETL")],[4,5.5,6],9)

    chapter(doc,"CHƯƠNG 3. PHÂN TÍCH VÀ THIẾT KẾ KIẾN TRÚC CLOUD")
    heading(doc,"3.1. Yêu cầu hệ thống và Cloud")
    para(doc,"Yêu cầu vận hành là cập nhật dữ liệu lặp lại, tách endpoint đọc khỏi ETL ghi, đưa web và API qua một cổng HTTP, kiểm tra readiness trước khi mở frontend và mô tả hạ tầng bằng cấu hình khai báo. Quy mô hướng tới dashboard học tập, không phải tải lớn hoặc dịch vụ đa vùng.")
    heading(doc,"3.2. Kiến trúc tổng thể")
    para(doc,"Luồng online: trình duyệt nhận web tĩnh từ Nginx; REST request đi qua /api/ được proxy đến API container. FastAPI điều phối router → service → repository, kiểm tra tham số, đọc SQLite chỉ đọc và trả JSON/CSV. ETL là luồng ngoại tuyến riêng. API không nạp mô hình ML cho mỗi request.")
    fig(doc,2,"02_cloud_architecture","Kiến trúc self-hosted theo Compose; khung máy chủ do nhóm quản lý, không có dịch vụ AWS trong luồng hiện hành.")
    heading(doc,"3.3. Mô hình dịch vụ và trạng thái thành phần")
    para(doc,"Hệ thống là ứng dụng container trên một máy chủ nhóm quản lý. Nếu host là VM do nhà cung cấp cấp phát, phần hạ tầng có thể thuộc IaaS; nhưng repo không xác nhận nhà cung cấp hay cấu hình VM. Ứng dụng web cho người dùng không đồng nghĩa có bằng chứng cung cấp SaaS bởi nhà cung cấp Cloud.")
    para(doc,"AWS ECS Fargate, ALB, S3, API Gateway, Cognito, SageMaker và CloudWatch chỉ xuất hiện trong thiết kế. ROADMAP đánh dấu A2–A18 là todo; không thấy Terraform hay log AWS. Chúng không được vẽ như tài nguyên đang chạy.")
    table(doc,["Thành phần","Trạng thái","Bằng chứng / cách hiểu"],[("API, ETL, SQLite, frontend","Implemented","Mã nguồn và OpenAPI hiện diện"),("Dockerfile, Compose, Nginx","Configured","Cấu hình hợp lệ; chưa chứng minh đang chạy server"),("hungthinhcloud","Unverified","Có tên server nhưng thiếu OS, URL, log triển khai"),("TLS public","Unverified","Chỉ có tls.conf.example; Compose mặc định HTTP :8080"),("AWS, SageMaker, backup/DR","Designed / Planned","Tài liệu có; chưa có hạ tầng triển khai"),("GitHub Actions","Planned","B7 todo; không có workflow CI"),("Load test/monitoring","Unverified","Không thấy kết quả tải hay dashboard vận hành")],[4,3,8.5],8.5)
    para(doc,"Bảng 1. Trạng thái xác minh các thành phần theo cấu hình và ROADMAP.",center=True)
    heading(doc,"3.4. Mạng và biên truy cập")
    para(doc,"Compose tạo mạng bridge mặc định. Nginx publish host port 8080; API chỉ nghe port 8000 trong mạng Compose và không có port mapping ra host. Nginx gọi upstream bằng hostname api. Không có cấu hình subnet, firewall hoặc security group trong repo. Vì vậy, inbound đến host phụ thuộc cấu hình ngoài workspace.")
    heading(doc,"3.5. Khả năng mở rộng và chịu lỗi")
    para(doc,"Stack khai báo một service web và một API trên một host; không có replicas, load balancer, cluster, autoscaling hay đa vùng. Restart policy giúp khởi động lại container khi tiến trình dừng; health check phát hiện API chưa sẵn sàng. Đây không phải HA cấp máy chủ: khi host hoặc đĩa dừng, không có node dự phòng hay replica tự động.")
    para(doc,"SQLite giảm số dịch vụ phải vận hành. ETL ghi DB tạm, commit và dùng os.replace để thay file hoàn chỉnh. Thiết kế ưu tiên đơn giản, nhưng chưa có số liệu xác nhận giới hạn tải; cập nhật file cần được vận hành trong môi trường filesystem phù hợp và không có kết nối cũ giữ file mở.")

    chapter(doc,"CHƯƠNG 4. HIỆN THỰC VÀ TRIỂN KHAI CLOUD")
    heading(doc,"4.1. Container và cấu hình Compose")
    para(doc,"Dockerfile dùng python:3.11-slim, cài dependency, tạo user waterdash, copy backend và ml, khai báo health check rồi chạy Uvicorn. Target test thêm công cụ phát triển; target ml có entrypoint SageMaker; target api là backend runtime. Frontend dùng nginx:1.27-alpine, không có bước build Node.")
    fig(doc,3,"03_deployment","Sơ đồ ba service Compose; ETL và test chạy theo profile, không phải tiến trình thường trực.")
    table(doc,["Service","Cấu hình","Dữ liệu và tiến trình"],[("api","target api; Python 3.11; :8000 nội bộ","user waterdash; cap_drop ALL; no-new-privileges; data/model :ro; restart unless-stopped"),("web","nginx:1.27-alpine; host 8080 → :80","web và nginx config mount :ro; phụ thuộc API healthy"),("etl","profile etl; target api","one-shot theo lệnh; mount data để ETL ghi"),("test","profile test; target test","pytest theo lệnh; bind mount source vào /app")],[2.1,5.2,8.2],8.5)
    para(doc,"Bảng 2. Cấu hình các service trong Docker Compose.",center=True)
    heading(doc,"4.2. Luồng dữ liệu và ETL")
    para(doc,"Script tải dữ liệu từ Figshare và kiểm tra MD5. ETL kiểm tra cột cần thiết, ngày thứ Hai, kiểu số, tọa độ, khóa trùng và tính nhất quán tọa độ; sau đó gắn quality flag. Giá trị implausible bị đánh dấu invalid, giá trị làm sạch thành NULL nhưng raw_value được giữ. Giá trị suspect được giữ và gắn cờ [9], [11].")
    para(doc,"Nội suy xử lý riêng từng cặp site × indicator; chỉ lấp gap tối đa 4 tuần có quan sát thật ở cả hai đầu. Giá trị nội suy nằm trong bảng riêng. Nếu model artifact tồn tại, ETL tái sử dụng ml/forecasting.py để sinh dự báo CODMn; thiếu artifact thì bỏ qua. Database được ghi vào file tạm, commit, đóng kết nối, rồi thay file đích bằng os.replace.")
    fig(doc,4,"04_data_flow","Luồng dữ liệu từ nguồn, qua ETL và database tới API và trình duyệt.")
    fig(doc,5,"05_request_workflow","Luồng request online và nạp dữ liệu ngoại tuyến.")
    heading(doc,"4.3. API và dữ liệu")
    para(doc,"API v1 tổ chức endpoint theo resource, trả schema hóa và chuẩn hóa lỗi. Có endpoint overview, alerts, sites, measurements, CSV export, forecasts, imputation, indicators, dataset và health. API chỉ đọc; config đến từ biến WATERDASH_* đọc qua pydantic-settings.")
    para(doc,"Ở phía trình duyệt, trang HTML tải thư viện Leaflet và ECharts từ jsDelivr, font từ Google Fonts và bản đồ nền từ dịch vụ tile của OpenStreetMap [11]. Đây là phụ thuộc ngoài lúc chạy giao diện, không phải dịch vụ do nhóm triển khai hoặc dịch vụ Cloud của dự án; dashboard cần kết nối Internet để tải các tài nguyên này.")
    fig(doc,6,"06_database_storage","Cấu trúc lưu trữ dẫn xuất; API đọc SQLite ở mode=ro còn ETL có quyền ghi.")
    heading(doc,"4.4. Bảo mật và giới hạn")
    table(doc,["Lớp","Cấu hình","Giới hạn"],[("Container API","USER waterdash; cap_drop ALL; no-new-privileges","Không giới hạn CPU/RAM trong Compose"),("File data/model","Volume :ro cho API","Backup và quyền host ở ngoài repo"),("HTTP headers","nosniff, SAMEORIGIN, Referrer, Permissions","HSTS chỉ có ở TLS example"),("Rate limit","20 r/s/IP, burst 40, nodelay","Chưa có load evidence"),("API","CORS allowlist; SQL tham số; lỗi chuẩn","Không thấy xác thực người dùng"),("TLS","Ví dụ TLS 1.2/1.3 riêng","Không có chứng chỉ hay bằng chứng đang dùng")],[3.1,6.2,6.2],8.5)
    para(doc,"Bảng 3. Cơ chế bảo mật hiện có và giới hạn xác minh.",center=True)
    para(doc,"Không đưa secret vào báo cáo. .env.example chỉ chứa giá trị mẫu, .env nằm trong gitignore. API chưa có xác thực/ủy quyền cho người dùng. Trước khi công khai, cần xác minh HTTPS, firewall, xác thực và giấy phép dataset.")
    heading(doc,"4.5. Vận hành, quan sát và CI/CD")
    para(doc,"Health check kiểm tra /api/v1/health; restart policy là unless-stopped. Compose profile etl và test chạy job theo lệnh. Không thấy cấu hình log retention, tập trung log, alert, tracing, dashboard, backup hoặc runbook trong stack. Không có .github/workflows; B7 todo. Hướng dẫn dựng là lệnh thủ công docker compose up -d --build, nhưng thiếu log/ảnh/release record chứng minh triển khai trên máy chủ.")

    chapter(doc,"CHƯƠNG 5. KIỂM THỬ VÀ ĐÁNH GIÁ")
    heading(doc,"5.1. Dữ liệu và thực nghiệm mô hình")
    para(doc,"File weekly.csv có dung lượng 28,632,561 byte; MD5 đo tại khảo sát là e5359de0f0ba74b9e684b74205b6ad97, khớp data/README.md. README ghi 149 site và 217,751 dòng toàn file. metrics.json ghi 54,697 hàng panel chỉ báo tuần và 49,148 ví dụ supervised; đây là phạm vi lọc khác nhau.")
    para(doc,"Tài liệu dự án ghi nguồn Figshare chưa nêu giấy phép dữ liệu. Nhóm cần xác nhận quyền sử dụng trước khi công khai dashboard; báo cáo giữ lại trích dẫn dataset và không suy diễn license [8], [11].")
    para(doc,"metrics.json ghi mô hình CODMn với horizon 7 ngày, 149 sites, mô hình gradient_boosting_residual, chiến lược persistence_residual và dữ liệu test đến 24/12/2018. MAE/RMSE có đơn vị mg/L; R² không đơn vị. Đây là đánh giá offline, không phải đo độ trễ/throughput của API hoặc Cloud.")
    test=metrics["test"]
    rows=[("Mô hình, toàn test",test["selected_model"]["n"],f'{test["selected_model"]["mae"]:.4f}',f'{test["selected_model"]["rmse"]:.4f}',f'{test["selected_model"]["r2"]:.4f}'),
          ("Mô hình, mẫu so sánh",test["selected_model_where_persistence_available"]["n"],f'{test["selected_model_where_persistence_available"]["mae"]:.4f}',f'{test["selected_model_where_persistence_available"]["rmse"]:.4f}',f'{test["selected_model_where_persistence_available"]["r2"]:.4f}'),
          ("Persistence baseline",test["persistence_baseline"]["n"],f'{test["persistence_baseline"]["mae"]:.4f}',f'{test["persistence_baseline"]["rmse"]:.4f}',f'{test["persistence_baseline"]["r2"]:.4f}')]
    table(doc,["Kết quả test","n","MAE mg/L","RMSE mg/L","R²"],rows,[5.3,1.4,2.6,2.6,1.8],8.5)
    para(doc,"Bảng 4. Kết quả CODMn trong ml/artifacts/metrics.json; so sánh baseline trên các dòng có lag-1.",center=True)
    para(doc,"Trên 8,946 trường hợp so sánh được, mô hình giảm MAE từ 0.5889 xuống 0.5793 mg/L (xấp xỉ 1.6%) và RMSE từ 1.0843 xuống 1.0521 mg/L. Mức chênh lệch nhỏ, chỉ mô tả tập test lịch sử; không chứng minh ưu thế vận hành hoặc khả năng khái quát ngoài giai đoạn được đánh giá.")
    heading(doc,"5.2. Kết quả nội suy")
    para(doc,"docs/imputation.md ghi nhận 28,065 giá trị được điền, tương đương 37.0% ô trống được xét; linear được chọn cho cả bốn chỉ báo sau masked evaluation. Trong gap 1–4 tuần, MAE linear thấp hơn LOCF khoảng 21–28% tùy chỉ báo/gap. Gap dài hơn 4 tuần và outage ở biên chuỗi vẫn để trống. Đây là đánh giá xử lý dữ liệu, không phải benchmark Cloud.")
    heading(doc,"5.3. Kiểm thử phần mềm và triển khai")
    para(doc,"Repository có tests cho API, ETL, phân lớp, nội suy, forecast, CSV export và ML. Không thấy log pytest/CI gần đây nên không xác nhận số lượng test đạt. Trong khảo sát này, docker compose config --quiet kết thúc thành công và checksum CSV được xác nhận. Không chạy test suite hay benchmark tải.")
    table(doc,["Hạng mục","Bằng chứng","Kết luận"],[("Compose","docker compose config --quiet","YAML hợp lệ; chưa khởi động stack"),("Dữ liệu","MD5 weekly.csv","Khớp checksum tài liệu"),("Tests","source tests/","Có test code; chưa xác nhận pass"),("Server deployment","không có log/ảnh","hungthinhcloud chưa được xác minh"),("Load test","không có kết quả","Không báo latency, throughput, concurrency, error rate"),("Resource/cost","không có metric/hóa đơn","Không nêu CPU, RAM, availability hay chi phí thực")],[3.2,5.3,7],8.5)
    para(doc,"Bảng 5. Bằng chứng kiểm thử và vận hành có trong workspace.",center=True)
    heading(doc,"5.4. Đánh giá kiến trúc")
    para(doc,"Ưu điểm: triển khai gọn; web/API tách biệt; database chỉ đọc ở API; ETL thay DB nguyên tử; target Docker riêng; healthcheck và rate limit được khai báo; dữ liệu nội suy tách khỏi quan trắc thật.")
    para(doc,"Giới hạn: một host và một SQLite file là điểm lỗi đơn; không có autoscaling, load balancing hay backup hiện thực; cấu hình HTTP mặc định; thiếu auth, CI/CD và giám sát tập trung; chưa đo tải/tài nguyên. Bằng chứng hiện tại cho thấy thực hành container trên hạ tầng nhóm quản lý, chưa đủ để gọi hệ thống cloud-native hoặc có HA đa vùng.")

    chapter(doc,"CHƯƠNG 6. KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN")
    heading(doc,"6.1. Kết luận")
    para(doc,"Waterdash hiện thực frontend tĩnh, Nginx reverse proxy, FastAPI và SQLite qua Docker Compose. ETL xử lý dữ liệu tuần, làm sạch, nội suy gap ngắn, tùy chọn dự báo CODMn rồi xuất DB dẫn xuất để API đọc. Kiến trúc giảm số thành phần vận hành, phù hợp ứng dụng học tập chạy trên một host.")
    para(doc,"Workspace xác nhận mã nguồn, cấu hình, dữ liệu và artifact ML tồn tại; cấu hình Compose và checksum đã kiểm tra. Bằng chứng chưa xác nhận server thực tế, TLS đang chạy, load test, CI/CD, backup/restore, monitoring, AWS hay chi phí Cloud. Báo cáo phân biệt thiết kế với vận hành để không phóng đại mức độ triển khai.")
    heading(doc,"6.2. Hướng phát triển")
    for x in ["Ghi nhận OS, Docker, firewall, domain và trạng thái HTTPS; lưu log triển khai có thể kiểm tra.","Bổ sung xác thực phù hợp nếu mở dashboard công khai; xác nhận license dữ liệu trước khi phát hành.","Thêm CI lint/test, lưu build artifact và quy trình rollback image.","Thiết lập sao lưu SQLite, retention log và diễn tập restore.","Đo latency, throughput, lỗi và concurrency bằng kịch bản lặp lại; ghi cấu hình phần cứng và image.","Chỉ triển khai AWS khi có quyền truy cập và kiểm soát ngân sách; ghi nhận trạng thái từng dịch vụ."]:
        p=doc.add_paragraph(style="List Number"); p.paragraph_format.left_indent=Cm(.65); p.add_run(x)
    heading(doc,"6.3. Thông tin nhóm cần bổ sung")
    para(doc,"Bổ sung lớp học, học kỳ/năm học, địa điểm, tên đề tài chính thức nếu có và rà soát thông tin trường/khoa trước khi nộp. Nếu có bằng chứng triển khai trên hungthinhcloud, cập nhật ngày, trạng thái, ảnh chụp đã che thông tin nhạy cảm và log phù hợp. Không chuyển thông số cấu hình thành số đo thực nghiệm.")

    chapter(doc,"TÀI LIỆU THAM KHẢO")
    refs=[
     (1,"P. Mell and T. Grance, “The NIST Definition of Cloud Computing,” NIST SP 800-145, 2011.","https://doi.org/10.6028/NIST.SP.800-145"),
     (2,"Docker, “Multi-stage builds,” Docker Docs.","https://docs.docker.com/build/building/multi-stage/"),
     (3,"Docker, “Networking in Compose,” Docker Docs.","https://docs.docker.com/compose/how-tos/networking/"),
     (4,"NGINX, “Module ngx_http_proxy_module,” official documentation.","https://nginx.org/en/docs/http/ngx_http_proxy_module.html"),
     (5,"NGINX, “Module ngx_http_limit_req_module,” official documentation.","https://nginx.org/en/docs/http/ngx_http_limit_req_module.html"),
     (6,"Docker, “Control startup and shutdown order in Compose,” Docker Docs.","https://docs.docker.com/compose/how-tos/startup-order/"),
     (7,"Python Software Foundation, “sqlite3 — DB-API 2.0 interface for SQLite databases.”","https://docs.python.org/3/library/sqlite3.html"),
     (8,"Lin, J. et al., “A water quality dataset in China,” figshare Dataset, 2023, v2.","https://doi.org/10.6084/m9.figshare.22584742.v2"),
     (9,"Ministry of Ecology and Environment of PRC, GB 3838-2002, Table 1 and clause 5.1.","https://www.mee.gov.cn/ywgz/fgbz/bz/bzwb/shjbh/shjzlbz/200206/W020061027509896672057.pdf"),
     (10,"FastAPI, “FastAPI in Containers — Docker,” official documentation.","https://fastapi.tiangolo.com/deployment/docker/"),
     (11,"Nhóm waterdash, mã nguồn và tài liệu workspace: AGENTS.md, deploy/, backend/, ml/, docs/api/, docs/imputation.md, data/README.md, docs/ROADMAP.md; khảo sát ngày 11/12/2026.",None)]
    for n,text,url in refs:
        p=doc.add_paragraph(); p.paragraph_format.left_indent=Cm(.8); p.paragraph_format.first_line_indent=Cm(-.8); p.paragraph_format.space_after=Pt(4)
        font(p.add_run(f"[{n}] "),10,color=NAVY); p.add_run(text)
        if url: font(p.add_run(" "+url),9,color=BLUE)
    heading(doc,"PHỤ LỤC A. PHƯƠNG ÁN AWS Ở TRẠNG THÁI THIẾT KẾ",1)
    para(doc,"docs/aws mô tả phương án tương lai gồm S3, CloudFront, API Gateway, Cognito, ECS Fargate, SageMaker, Step Functions, EventBridge, CloudWatch, backup và DR. ROADMAP ghi A2–A18 là todo; không có Terraform hoặc log triển khai trong workspace. Sơ đồ và ước tính chi phí trong nhóm tài liệu này là thiết kế/ước lượng, không phải tài nguyên hoặc hóa đơn thực tế.")
    # The table of contents is a static editable table so it renders consistently outside Word too.
    dest=OUT/"Cloud_Computing_Final_Report.docx"; doc.save(dest); print(dest)


if __name__ == "__main__": build()
