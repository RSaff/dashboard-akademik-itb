import gzip
import shutil
import sqlite3
import tempfile
from contextlib import closing
from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from streamlit.components.v1 import html as render_frame


ROOT = Path(__file__).resolve().parent
DB = ROOT / "dashboard.sqlite3"
CHART_TOOLTIP = (ROOT / "chart-tooltip.js").read_text(encoding="utf-8")
MONITORING_TEMPLATE = (ROOT / "monitoring.html").read_text(encoding="utf-8")
NAV = ("Overview", "Pendaftar", "Aktif", "Lulus")
BLUE = "#4F79B7"
GRAD_BLUE = "#416DA7"
ORANGE = "#D97745"
LAYOUT = {
    "Overview": {
        "filters": (925, 102, 973, 100), "kpis": (18, 226, 1880, 194),
        "score": (18, 447, 1880, 601),
    },
    "Pendaftar": {
        "filters": (814, 89, 1084, 95), "kpis": (17, 183, 1880, 150),
        "trend": (13, 353, 608, 366), "faculty": (636, 353, 634, 366),
        "province": (1286, 353, 612, 366), "gender": (13, 733, 608, 328),
        "deciles": (635, 733, 635, 328), "ukt": (1287, 733, 612, 328),
    },
    "Aktif": {
        "filters": (864, 72, 1026, 95), "kpis": (16, 171, 1409, 150),
        "status": (16, 334, 456, 358), "trend": (480, 334, 945, 358),
        "scatter": (1437, 170, 471, 521), "gaps": (14, 700, 670, 365),
        "monitor": (704, 700, 1203, 365),
    },
    "Lulus": {
        "filters": (923, 70, 967, 95), "kpis": (16, 164, 1308, 124),
        "trend": (16, 299, 642, 351), "faculty": (686, 302, 554, 348),
        "duration": (1258, 298, 640, 348), "scatter": (16, 662, 946, 402),
        "grade": (995, 662, 896, 402),
    },
}
ADMISSIONS = """SUM(jumlah_pendaftaran) AS aplikasi, SUM(status_diterima) AS diterima,
                SUM(status_daftar_ulang) AS daftar_ulang"""
ACADEMIC = """COUNT(DISTINCT CASE WHEN is_aktif=1 THEN id_mahasiswa END) AS aktif,
              AVG(CASE WHEN is_aktif=1 THEN ipk END) AS rata_ipk,
              SUM(CASE WHEN is_aktif=1 THEN is_di_bawah_target ELSE 0 END) AS kurang_sks,
              SUM(CASE WHEN is_aktif=1 THEN is_melewati_masa_studi_belum_lulus ELSE 0 END)
                  AS melewati"""
GRADUATES = """SUM(jumlah_lulusan) AS lulusan, AVG(ipk_akhir) AS rata_ipk,
               AVG(lama_studi_semester) AS rata_lama,
               SUM(CASE WHEN kategori_kelulusan='Tepat Waktu' THEN jumlah_lulusan ELSE 0 END)
                   AS tepat_waktu"""


@st.cache_data(show_spinner=False, max_entries=256)
def query(table, fields, filters=(), group="", tail=""):
    conditions, values = [], []
    for field, selected in filters:
        if selected:
            conditions.append(f"{field} IN ({', '.join('?' for _ in selected)})")
            values.extend(selected)
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    group_by = f" GROUP BY {group}" if group else ""
    with closing(sqlite3.connect(database_path().as_uri() + "?mode=ro", uri=True)) as db:
        return pd.read_sql_query(
            f"SELECT {fields} FROM {table}{where}{group_by} {tail}", db, params=values
        )


@st.cache_resource(show_spinner=False)
def database_directory():
    folder = tempfile.TemporaryDirectory(prefix="dashboard-itb-")
    with gzip.open(DB.with_suffix(".sqlite3.gz"), "rb") as packed, (
        Path(folder.name) / DB.name
    ).open("wb") as unpacked:
        shutil.copyfileobj(packed, unpacked)
    return folder


def database_path():
    if DB.is_file():
        return DB
    return Path(database_directory().name) / DB.name


def options(table, field, filters=()):
    return query(
        table, f"DISTINCT {field}", filters, tail=f"ORDER BY {field}"
    )[field].dropna().tolist()


def ratio(numerator, denominator):
    return numerator.div(denominator.where(denominator > 0)).mul(100)


def number(value, digits=0):
    if pd.isna(value):
        return "N/A"
    return f"{value:,.{digits}f}"


def percent(numerator, denominator, digits=2):
    if not denominator or pd.isna(denominator):
        return "N/A"
    return number(100 * numerator / denominator, digits) + "%"


def metrics(items, panel="standard"):
    with st.container(key=f"kpi-{panel}"):
        for column, item in zip(st.columns(len(items), gap="medium"), items):
            column.html(metric_markup(item))


def metric_markup(item):
    label, value, *units = item
    unit = f"<span>{escape(units[0])}</span>" if units else ""
    return (f"<div class='pbi-kpi'><div class='pbi-kpi-label'>{escape(label)}</div>"
            f"<div class='pbi-kpi-value'>{escape(value)}{unit}</div></div>")


def subtitle(title):
    st.markdown(f"#### {title}")


def slot(name):
    return st.container(key=f"slot-{name}")


def chart_tooltip(*rows, heading=None, extra=()):
    return dict(tooltip=dict(rows=rows, heading=heading, extra=extra))


def plot(area, title, figure, *, note=None, legend=None, grid_x=False, grid_y=False, font_size=18):
    _, _, panel_width, panel_height = LAYOUT[st.session_state.active_page][area]
    height = panel_height - (98 if note else 68)
    legend_settings = (
        dict(x=.5, y=-.21, xanchor="center", yanchor="top")
        if legend == "bottom" else dict(x=1, y=1.04, xanchor="right", yanchor="bottom")
    )
    show_legend = bool(legend and len(figure.data) > 1)
    figure.update_layout(
        height=height, width=panel_width - 34, autosize=False,
        margin=dict(t=23 if show_legend and legend == "top" else 8,
                    b=37 if show_legend and legend == "bottom" else 13, l=8, r=14),
        font=dict(family="Segoe UI, Arial, sans-serif", size=13, color="#333333"),
        paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF", showlegend=show_legend,
        legend=dict(orientation="h", title_text="", font=dict(size=12), **legend_settings),
        hoverlabel=dict(namelength=-1), separators=".,",
    )
    figure.update_traces(hovertemplate=None, hoverinfo="none")
    figure.update_xaxes(automargin=True, showgrid=grid_x, gridcolor="#ECECEC", zeroline=False)
    figure.update_yaxes(automargin=True, showgrid=grid_y, gridcolor="#ECECEC", zeroline=False)
    with slot(area), st.container(border=True, key=f"visual-{area}"):
        if font_size == 15:
            st.markdown(f"##### {title}")
        else:
            subtitle(title)
        if note:
            st.caption(note)
        document = figure.to_html(
            include_plotlyjs="cdn", full_html=False,
            config={"displayModeBar": False, "responsive": False, "scrollZoom": False},
            post_script=CHART_TOOLTIP,
        )
        render_frame(
            "<style>html,body{margin:0;overflow:hidden}</style>" + document,
            height=height, width=panel_width - 34, scrolling=False, tab_index=0,
        )


def matrix_table(area, title, matrix, scale, *, precision=0, font_size=18):
    with slot(area), st.container(border=True, key=f"visual-{area}"):
        tag = "h5" if font_size == 15 else "h4"
        title_markup = f"<{tag}>{escape(title)}</{tag}>"
        if matrix.empty:
            st.html(title_markup)
            return
        lower, upper = matrix.min().min(), matrix.max().max()
        start, end = [tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in scale]
        cells = []
        for index, row in matrix.iterrows():
            values = [f"<th scope='row'>{escape(str(index))}</th>"]
            for column, value in row.items():
                if pd.isna(value):
                    values.append("<td></td>")
                    continue
                amount = (value - lower) / (upper - lower) if upper > lower else .5
                fill = ",".join(str(round(a + (b - a) * amount)) for a, b in zip(start, end))
                detail = f"{index} · {column}"
                values.append(f"<td style='background:rgb({fill})' "
                              f"data-pbi-tooltip='{escape(detail, quote=True)}'>{value:.{precision}f}%</td>")
            cells.append("<tr>" + "".join(values) + "</tr>")
        headers = [matrix.index.name or "", *matrix.columns]
        heading = "".join(f"<th scope='col'>{escape(str(label))}</th>" for label in headers)
        st.html(f"{title_markup}<div class='pbi-table'><table><thead><tr>{heading}</tr></thead>"
                f"<tbody>{''.join(cells)}</tbody></table></div>")


def combo(area, title, data, x, count, rate, count_label, rate_label, colors, *, graduation=False):
    categories = data[x].astype(str).tolist()
    positions = list(range(len(categories)))
    period_label = "tahun_kelulusan" if graduation else "Semester Akademik"
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    count_details = [[category] for category in categories] if graduation else [
        [category, count_sks] for category, count_sks in zip(categories, data.kurang_sks)
    ]
    count_rows = [(period_label, 0), (count_label, "y", "0")]
    rate_rows = [(period_label, 0), (rate_label, "y", "2%")]
    if not graduation:
        count_rows.append(("Mhs Di Bawah Target SKS", 1, "0"))
        rate_rows.append(("Mhs Di Bawah Target SKS", 1, "0"))
    fig.add_bar(
        x=positions, y=data[count], customdata=count_details,
        name=count_label, marker_color=colors[0], width=.52,
        text=[number(value) for value in data[count]] if graduation else None,
        textposition="outside", cliponaxis=False,
        meta=chart_tooltip(*count_rows),
    )
    fig.add_scatter(
        x=positions, y=data[rate], customdata=count_details, name=rate_label,
        mode="lines",
        line=dict(color=colors[1], width=2.5, shape="spline"), secondary_y=True,
        meta=chart_tooltip(*rate_rows),
    )
    upper_count = data[count].max() if not data.empty else 0
    fig.update_xaxes(type="linear", tickangle=0, tickmode="array", tickvals=positions, ticktext=categories,
                     range=[-.53, len(positions) - .47] if positions else None)
    fig.update_yaxes(
        visible=not graduation, range=[0, upper_count * 1.2] if upper_count > 0 else None,
        tickformat="~s", secondary_y=False,
    )
    rates = data[rate].dropna()
    if not rates.empty:
        step = 10 if graduation else 2
        low = max(0, (int(rates.min()) // step) * step - (step if not graduation else 0))
        high = min(100, (int(rates.max()) // step + 1) * step)
        upper = min(102, high + 2) if graduation else high
        limits = [low, max(low + step, upper)]
        fig.update_yaxes(range=limits, tick0=low, dtick=step, ticksuffix="%", secondary_y=True)
    if graduation:
        for position, value in zip(positions, data[rate]):
            if pd.notna(value):
                fig.add_annotation(
                    x=position, y=value, yref="y2", text=f"{value:.1f}%", showarrow=False,
                    yshift=-11, bgcolor="rgba(255,255,255,.82)", borderpad=1,
                    font=dict(size=12, color="#4B4B4B"),
                )
    plot(area, title, fig, legend="bottom" if graduation else "top", grid_y=not graduation)


def faculty_filter(table):
    selected = st.multiselect(
        "Fakultas/Sekolah", options(table, "fakultas"), placeholder="All",
        key=f"{st.session_state.active_page}-faculty",
    )
    return ("fakultas", selected)


def program_filter(table, field, faculty):
    programs = options(table, field, (faculty,))
    key = f"{st.session_state.active_page}-program"
    selected = st.session_state.get(key, [])
    allowed = [program for program in selected if program in programs]
    if allowed != selected:
        st.session_state[key] = allowed
    return st.multiselect("Program Studi", programs, placeholder="All", key=key)


def report_filters(title, count, *, widths=None):
    with slot("title"):
        st.header(title)
    with slot("filters"):
        return st.columns(widths or count)


def overview():
    first, second, third, fourth = report_filters("Overview Eksekutif", 4, widths=[226, 277, 226, 226])
    years = options("admissions", "tahun_penerimaan")
    graduation_years = options("graduates", "tahun_kelulusan")
    semesters = options("academic", "semester_akademik")
    with first:
        intake = st.selectbox(
            "Tahun Penerimaan", years, index=len(years) - 1,
            help="Mengubah kartu Masuk dan kolom Tingkat Diterima di Scorecard.",
        )
    with second:
        semester = st.selectbox(
            "Semester Akademik", semesters, index=len(semesters) - 1,
            help="Mengubah kartu Belajar dan semua kolom di Scorecard.",
            key="Overview-semester",
        )
    with third:
        faculty = faculty_filter("admissions")
    with fourth:
        graduation = st.selectbox(
            "Tahun Kelulusan", graduation_years, index=len(graduation_years) - 1,
            help="Mengubah kartu Lulus dan kolom Lulus serta Rata IPK Akhir di Scorecard.",
        )

    intake_filters = (faculty, ("tahun_penerimaan", [intake]))
    current_filters = (faculty, ("semester_akademik", [semester]))
    grad_filters = (faculty, ("tahun_kelulusan", [graduation]))
    a = query("admissions", ADMISSIONS, intake_filters).iloc[0]
    b = query("academic", ACADEMIC, current_filters).iloc[0]
    c = query("graduates", GRADUATES, grad_filters).iloc[0]
    with slot("kpis"):
        journey_columns = st.columns(3, gap="large")
    for column, label, items in zip(
        journey_columns,
        ("Masuk", "Belajar", "Lulus"),
        (
            [("Jumlah Daftar Ulang", number(a.daftar_ulang)), ("Acceptance Rate", percent(a.diterima, a.aplikasi))],
            [("Mahasiswa Aktif", number(b.aktif)), ("% Di Bawah Target SKS", percent(b.kurang_sks, b.aktif))],
            [("Jumlah Lulusan", number(c.lulusan)), ("Jumlah Lulus Tepat Waktu", number(c.tepat_waktu))],
        ),
    ):
        cards = "".join(metric_markup(item) for item in items)
        column.html(f"<section class='journey journey-{label.lower()}'>"
                    f"<h4>{escape(label)}</h4><div class='journey-metrics'>{cards}</div></section>")

    fa = query("admissions", "fakultas, " + ADMISSIONS, intake_filters, "fakultas")
    fb = query("academic", "fakultas, " + ACADEMIC, current_filters, "fakultas")
    fc = query("graduates", "fakultas, " + GRADUATES, grad_filters, "fakultas")
    score = fa.merge(fb[["fakultas", "aktif", "kurang_sks"]], on="fakultas", how="outer")
    score = score.merge(fc[["fakultas", "lulusan", "tepat_waktu", "rata_ipk"]], on="fakultas", how="outer")
    score["Tingkat diterima"] = ratio(score.diterima, score.aplikasi)
    score["Di bawah target SKS"] = ratio(score.kurang_sks, score.aktif)
    score["Lulus tepat waktu"] = ratio(score.tepat_waktu, score.lulusan)
    score = score.sort_values("Di bawah target SKS", ascending=False)
    score = score[["fakultas", "Tingkat diterima", "Di bawah target SKS", "Lulus tepat waktu", "rata_ipk"]]
    score.columns = ["Fakultas", "Tingkat Diterima", "Di Bawah Target SKS", "Lulus Tepat Waktu", "Rata IPK Akhir"]
    for field, fmt in zip(score.columns[1:], ("{:.2f}%", "{:.2f}%", "{:.1f}%", "{:.2f}")):
        score[field] = score[field].map(lambda value: fmt.format(value) if pd.notna(value) else "")
    with slot("score"), st.container(border=True, key="scorecard"):
        st.html("<h4>Scorecard Lintas Fakultas/Sekolah</h4><div class='pbi-table'>"
                + score.to_html(index=False, border=0) + "</div>")


def admissions():
    cols = report_filters("Mahasiswa Pendaftar", 5)
    with cols[0]:
        years = st.multiselect("Tahun Penerimaan", options("admissions", "tahun_penerimaan"), placeholder="All")
    with cols[1]:
        faculty = faculty_filter("admissions")
    with cols[2]:
        program = program_filter("admissions", "program_studi_pilihan", faculty)
    with cols[3]:
        route = st.multiselect("Jalur Masuk", options("admissions", "jalur_masuk"), placeholder="All")
    with cols[4]:
        province = st.multiselect("Provinsi Asal", options("admissions", "provinsi_asal"), placeholder="All")
    other = (("program_studi_pilihan", program), ("jalur_masuk", route), ("provinsi_asal", province))
    base = (faculty, *other)
    filters = (*base, ("tahun_penerimaan", years))
    totals = query("admissions", ADMISSIONS, filters).iloc[0]
    routes = query("admissions", "skema_penerimaan, " + ADMISSIONS, filters, "skema_penerimaan")
    registered = routes.set_index("skema_penerimaan").daftar_ulang
    with slot("kpis"):
        metrics([
            ("Total Pendaftaran", number(totals.aplikasi)),
            ("Diterima", number(totals.diterima)),
            ("Daftar Ulang", number(totals.daftar_ulang)),
            ("Acceptance Rate", percent(totals.diterima, totals.aplikasi)),
            ("Langsung ke Prodi", number(registered.get("Langsung Prodi", 0))),
            ("Melalui Fakultas/Sekolah", number(registered.get("Melalui Fakultas/Sekolah", 0))),
        ])

    trend = query("admissions", "tahun_penerimaan, " + ADMISSIONS, filters, "tahun_penerimaan")
    baseline = query("admissions", ADMISSIONS, (*base, ("tahun_penerimaan", [2020]))).iloc[0]
    fig = go.Figure()
    intake_details = trend[["aplikasi", "daftar_ulang", "diterima"]]
    for field, label, color in (
        ("aplikasi", "Pendaftar", "#2469B4"),
        ("daftar_ulang", "Daftar Ulang", "#169F9A"),
        ("diterima", "Diterima", "#19876A"),
    ):
        if pd.notna(baseline[field]) and baseline[field] > 0:
            fig.add_scatter(
                x=trend.tahun_penerimaan, y=trend[field] / baseline[field] * 100,
                customdata=intake_details, name=label, mode="lines+markers", line_color=color,
                meta=chart_tooltip(("$series", "y", "2", True), heading="x", extra=(
                    ("Jumlah Aplikasi", 0, "0"), ("Jumlah Daftar Ulang", 1, "0"), ("Jumlah Diterima", 2, "0"),
                )),
            )
    fig.update_layout(hovermode="x")
    fig.update_xaxes(type="category", showspikes=True, spikemode="across", spikesnap="cursor",
                     spikecolor="#A8A8A8", spikethickness=1, spikedash="solid")
    fig.update_yaxes(title_text="Index")
    plot("trend", "Perkembangan Penerimaan (2020 = 100)", fig,
         note="Membandingkan pertumbuhan ketiga tahap dengan skala yang sama", legend="bottom", grid_y=True)

    faculty_filters = (*other, ("tahun_penerimaan", years))
    summary = query("admissions", "fakultas, " + ADMISSIONS, faculty_filters, "fakultas")
    summary["tingkat"] = ratio(summary.diterima, summary.aplikasi)
    fig = px.bar(summary.sort_values("tingkat"), x="tingkat", y="fakultas",
                 text="tingkat", custom_data=["aplikasi", "diterima"], color_discrete_sequence=[BLUE])
    fig.update_traces(
        texttemplate="%{text:.2f}%", textposition="outside", cliponaxis=False,
        meta=chart_tooltip(("fakultas", "y"), ("Acceptance Rate", "x", "2%"),
                           ("Pendaftar", 0, "0"), ("Diterima", 1, "0")),
    )
    fig.update_xaxes(title=None, ticksuffix="%", rangemode="tozero")
    fig.update_yaxes(title=None)
    plot("faculty", "Tingkat Diterima Berdasarkan Fakultas", fig)

    geo = query("admissions", "provinsi_asal, " + ADMISSIONS, filters, "provinsi_asal",
                "HAVING SUM(status_daftar_ulang)>0 ORDER BY daftar_ulang DESC, provinsi_asal LIMIT 10")
    fig = px.bar(geo.iloc[::-1], x="daftar_ulang", y="provinsi_asal", text="daftar_ulang",
                 custom_data=["aplikasi", "diterima"], color_discrete_sequence=[BLUE])
    fig.update_traces(
        texttemplate="%{text:,}", textposition="outside", cliponaxis=False,
        meta=chart_tooltip(("Provinsi Asal", "y"), ("Daftar Ulang", "x", "0"),
                           ("Diterima", 1, "0"), ("Jumlah Aplikasi", 0, "0")),
    )
    fig.update_xaxes(title=None, tickformat=",d", rangemode="tozero")
    fig.update_yaxes(title=None)
    plot("province", "Top 10 Provinsi Asal Mahasiswa Daftar Ulang", fig, grid_x=True)

    gender = query("admissions", "fakultas, gender, " + ADMISSIONS, filters, "fakultas, gender",
                   "HAVING SUM(status_daftar_ulang)>0")
    denom = gender.groupby("fakultas").daftar_ulang.transform("sum")
    gender["persen"] = ratio(gender.daftar_ulang, denom)
    order = gender.groupby("fakultas").daftar_ulang.sum().sort_values().index.tolist()
    fig = px.bar(gender, x="persen", y="fakultas", color="gender", custom_data=["daftar_ulang", "diterima"],
                 category_orders={"gender": ["Laki-laki", "Perempuan"], "fakultas": order[::-1]},
                 color_discrete_map={"Laki-laki": "#3D68A9", "Perempuan": "#E667B9"})
    fig.update_traces(meta=chart_tooltip(
        ("fakultas", "y"), ("Gender", "series"), ("Daftar Ulang", 0, "0"),
        ("Persentase", "x", "2%"), ("Diterima", 1, "0"),
    ))
    fig.add_vline(x=50, line_width=1.5, line_color="#9B9B9B", layer="above")
    fig.update_xaxes(title=None, ticksuffix="%", range=[0, 100], dtick=50)
    fig.update_yaxes(title=None)
    plot("gender", "Komposisi Gender Mahasiswa Baru", fig, legend="top", grid_x=True, font_size=15)

    deciles = query("admissions", "desil_ekonomi, " + ADMISSIONS, filters, "desil_ekonomi",
                    "HAVING desil_ekonomi BETWEEN 1 AND 10 ORDER BY desil_ekonomi")
    deciles["persen"] = ratio(
        deciles.daftar_ulang, pd.Series(deciles.daftar_ulang.sum(), index=deciles.index)
    )
    fig = px.bar(deciles, x="desil_ekonomi", y="persen", text="persen", custom_data=["daftar_ulang"],
                 labels={"desil_ekonomi": "Desil Ekonomi", "persen": "Persentase (%)"})
    fig.update_traces(
        marker_color=["#2879C7" if value == deciles.persen.max() else "#B5C5D9" for value in deciles.persen],
        texttemplate="%{text:.1f}%", textposition="outside", cliponaxis=False,
        meta=chart_tooltip(("Desil Ekonomi", "x"), ("% Desil Ekonomi", "y", "2%"), ("Daftar Ulang", 0, "0")),
    )
    fig.update_yaxes(ticksuffix="%", rangemode="tozero")
    fig.update_xaxes(type="category")
    plot("deciles", "Distribusi Desil Ekonomi Mahasiswa Daftar Ulang", fig, grid_y=True)

    ukt = query("admissions", "jalur_masuk, kategori_ukt, " + ADMISSIONS, filters,
                "jalur_masuk, kategori_ukt", "HAVING kategori_ukt GLOB 'UKT [1-8]'")
    ukt["persen"] = ratio(ukt.daftar_ulang, ukt.groupby("jalur_masuk").daftar_ulang.transform("sum"))
    matrix = ukt.pivot(index="jalur_masuk", columns="kategori_ukt", values="persen")
    route_order = ["SNBT", "SNBP Reguler", "SNBP Peminatan", "SM-ITB Reguler", "SM-ITB Peminatan"]
    matrix = matrix.reindex([route for route in route_order if route in matrix.index])
    matrix.index.name = "Jalur Masuk"
    matrix_table("ukt", "Kategori UKT Menurut Jalur Masuk", matrix, ("#EAF2FA", "#3F73B5"), font_size=15)


def active_students():
    cols = report_filters("Mahasiswa Aktif", 4)
    with cols[0]:
        semesters = options("academic", "semester_akademik")
        semester = st.selectbox(
            "Semester Akademik", semesters, index=len(semesters) - 1, key="Aktif-semester",
        )
    with cols[1]:
        faculty = faculty_filter("academic")
    with cols[2]:
        program = program_filter("academic", "program_studi", faculty)
    with cols[3]:
        cohorts = st.multiselect("Angkatan", options("academic", "angkatan"), placeholder="All", key="Aktif-angkatan")
    selection = (faculty, ("angkatan", cohorts), ("program_studi", program))
    current = (*selection, ("semester_akademik", [semester]))
    total = query("academic", ACADEMIC, current).iloc[0]
    with slot("kpis"):
        metrics([
            ("Mahasiswa Aktif", number(total.aktif)),
            ("Rata-Rata IPK", number(total.rata_ipk, 2)),
            ("Di Bawah Target SKS", percent(total.kurang_sks, total.aktif)),
            ("Melewati Masa Studi", number(total.melewati)),
        ], panel="active")

    faculty_stats = query("academic", "fakultas, " + ACADEMIC, current, "fakultas", "HAVING SUM(is_aktif)>0")
    faculty_stats["persen"] = ratio(faculty_stats.kurang_sks, faculty_stats.aktif)
    priorities = set()
    if total.aktif:
        overall_sks = 100 * total.kurang_sks / total.aktif
        candidates = faculty_stats[(faculty_stats.persen > overall_sks) & (faculty_stats.rata_ipk < total.rata_ipk)]
        priorities = set(candidates.sort_values(
            ["persen", "rata_ipk", "fakultas"], ascending=[False, True, True]
        ).head(3).fakultas)
    fig = bubble_chart(
        faculty_stats, "rata_ipk", "persen", "aktif",
        [ORANGE if unit in priorities else BLUE for unit in faculty_stats.fakultas],
        "Rata-Rata IPK", "Di Bawah Target SKS (%)", size=55, detail_columns=["aktif", "kurang_sks"],
        tooltip=chart_tooltip(("fakultas", "text"), ("Rata IPK Aktif", "x", "2"),
                              ("% Di Bawah Target SKS", "y", "2%"), ("Mahasiswa Aktif", 0, "0"),
                              ("Mhs Di Bawah Target SKS", 1, "0")),
    )
    fig.update_yaxes(ticksuffix="%")
    plot("scatter", "IPK dan Kesenjangan SKS Menurut Fakultas", fig,
         note="Oranye = 3 fakultas prioritas berdasarkan IPK dan ketercapaian SKS",
         grid_x=True, grid_y=True, font_size=15)

    status = query("academic", "status_akademik, COUNT(DISTINCT id_mahasiswa) AS jumlah", current,
                   "status_akademik", "ORDER BY jumlah")
    fig = px.bar(status, x="jumlah", y="status_akademik", text="jumlah")
    fig.update_traces(texttemplate="%{text:,}", textposition="outside", cliponaxis=False,
                      marker_color=[BLUE if item == "Aktif" else "#9CA3AF" for item in status.status_akademik],
                      meta=chart_tooltip(("Status Akademik", "y"), ("Jumlah Mahasiswa per Status", "x", "0")))
    fig.update_xaxes(visible=False, range=[0, status.jumlah.max() * 1.25] if not status.empty else None)
    fig.update_yaxes(title=None)
    plot("status", "Distribusi Status Akademik Mahasiswa", fig, font_size=15)

    trend = query("academic", "semester_akademik, urutan_periode, " + ACADEMIC, selection,
                  "urutan_periode, semester_akademik", "ORDER BY urutan_periode")
    trend["persen"] = ratio(trend.kurang_sks, trend.aktif)
    trend["semester_akademik"] = trend.semester_akademik.str.replace(" ", "<br>", n=1, regex=False)
    combo("trend", "Tren Mahasiswa Aktif dan Kesenjangan SKS", trend, "semester_akademik",
          "aktif", "persen", "Mahasiswa Aktif", "% Di Bawah Target SKS", (BLUE, "#DDA451"))

    gaps = query("academic", "fakultas, angkatan, " + ACADEMIC, current, "fakultas, angkatan",
                 "HAVING angkatan NOT IN (2017, 2018) AND SUM(is_aktif)>0")
    gaps["persen"] = ratio(gaps.kurang_sks, gaps.aktif)
    matrix = gaps.pivot(index="fakultas", columns="angkatan", values="persen")
    matrix.index.name = "Fakultas"
    matrix_table("gaps", "Kesenjangan SKS Menurut Fakultas dan Angkatan", matrix, ("#F8E9E2", "#D97745"))

    with slot("monitor"), st.container(key="monitoring"):
        monitoring_table(current)


def bubble_chart(data, x, y, count, colors, x_label, y_label, *, size, detail_columns, tooltip):
    fig = go.Figure(go.Scatter(
        x=data[x], y=data[y], mode="markers+text", text=data.fakultas,
        textposition="bottom center", textfont=dict(color="#424242", size=13),
        customdata=data[detail_columns], meta=tooltip,
        marker=dict(size=data[count], sizemode="area",
                    sizeref=2 * max(data[count].max(), 1) / size**2 if not data.empty else 1,
                    sizemin=5, color=colors, opacity=.75, line=dict(width=1, color="#FFFFFF")),
    ))
    fig.update_xaxes(title=x_label, tickformat=".2f")
    fig.update_yaxes(title=y_label, tickformat=".1f")
    return fig


def monitoring_table(current):
    table = query(
        "academic", "id_mahasiswa, program_studi, angkatan, ipk, sks_kumulatif, "
        "target_sks, selisih_sks, status_masa_studi",
        (*current, ("is_aktif", [1])), tail="ORDER BY selisih_sks, id_mahasiswa",
    )
    data = table.to_json(orient="values", force_ascii=False).replace("<", "\\u003c")
    _, _, width, height = LAYOUT["Aktif"]["monitor"]
    render_frame(
        MONITORING_TEMPLATE.replace("__MONITORING_DATA__", data),
        width=width - 2, height=height - 2, scrolling=False, tab_index=0,
    )


def graduates():
    cols = report_filters("Mahasiswa Lulus", 4)
    with cols[0]:
        years = options("graduates", "tahun_kelulusan")
        selected_years = st.multiselect(
            "Tahun Kelulusan", years, default=years[-2:], placeholder="All",
            help=(
                "Kartu ringkasan, selisih ketepatan waktu, distribusi lama studi, dan scatter plot "
                "mengikuti tahun yang dipilih. Tren kelulusan dan komposisi predikat tetap "
                "menampilkan semua tahun."
            ),
        )
    with cols[1]:
        faculty = faculty_filter("graduates")
    with cols[2]:
        program = program_filter("graduates", "program_studi", faculty)
    with cols[3]:
        cohorts = st.multiselect("Angkatan", options("graduates", "angkatan"), placeholder="All", key="Lulus-angkatan")
    base = (("tahun_kelulusan", selected_years), ("angkatan", cohorts))
    filters = (*base, faculty, ("program_studi", program))
    historical = (("angkatan", cohorts), faculty, ("program_studi", program))
    total = query("graduates", GRADUATES, filters).iloc[0]
    with slot("kpis"):
        metrics([
            ("Jumlah Lulusan", number(total.lulusan)),
            ("Lulus Tepat Waktu", percent(total.tepat_waktu, total.lulusan, 1)),
            ("Rata-rata Lama Studi", number(total.rata_lama, 2), "Semester"),
            ("Rata-rata IPK Akhir", number(total.rata_ipk, 2), "/4"),
        ])

    trend = query("graduates", "tahun_kelulusan, " + GRADUATES, historical, "tahun_kelulusan")
    trend["persen"] = ratio(trend.tepat_waktu, trend.lulusan)
    combo("trend", "Tren Kelulusan dan Ketepatan Waktu", trend, "tahun_kelulusan",
          "lulusan", "persen", "Jumlah Lulusan", "% Lulus Tepat Waktu", (GRAD_BLUE, "#E08A44"),
          graduation=True)

    summary = query("graduates", "fakultas, " + GRADUATES, filters, "fakultas")
    summary["persen"] = ratio(summary.tepat_waktu, summary.lulusan)
    benchmark = query("graduates", GRADUATES, base).iloc[0]
    benchmark_rate = 100 * benchmark.tepat_waktu / benchmark.lulusan if benchmark.lulusan else None
    summary["Selisih"] = summary.persen - benchmark_rate if benchmark_rate is not None else float("nan")
    variance = summary.sort_values("Selisih")
    colors = ["#347D72" if value >= 0 else "#C97765" for value in variance.Selisih]
    fig = go.Figure(go.Bar(
        x=variance.Selisih, y=variance.fakultas, orientation="h", marker_color=colors,
        text=variance.Selisih, texttemplate="%{text:.1f}", textposition="outside", cliponaxis=False,
        customdata=variance.assign(itb=benchmark_rate)[["persen", "itb", "lulusan"]],
        meta=chart_tooltip(("fakultas", "y"), ("Selisih Tepat Waktu vs ITB", "x", "2"),
                           ("% Lulus Tepat Waktu", 0, "2%"), ("% Lulus Tepat Waktu ITB", 1, "2%"),
                           ("Jumlah Lulusan", 2, "0")),
    ))
    if not variance.empty:
        max_gap = max(abs(variance.Selisih.min()), abs(variance.Selisih.max()), .2)
        fig.update_xaxes(range=[-1.25 * max_gap, 1.25 * max_gap])
    fig.update_xaxes(visible=False)
    plot("faculty", "Selisih Kelulusan Tepat Waktu terhadap ITB", fig)

    duration = query("graduates", "lama_studi_semester, " + GRADUATES, filters, "lama_studi_semester")
    duration["persen"] = ratio(duration.tepat_waktu, duration.lulusan)
    fig = px.bar(duration, x="lama_studi_semester", y="lulusan", text="lulusan",
                 custom_data=["persen"], color_discrete_sequence=[GRAD_BLUE],
                 labels={"lama_studi_semester": "Lama Studi", "lulusan": "Jumlah Lulusan",
                         "persen": "Lulus Tepat Waktu (%)"})
    fig.update_traces(texttemplate="%{text:,}", textposition="outside", cliponaxis=False, width=.51,
                      meta=chart_tooltip(("Lama Studi", "x", "0"), ("Jumlah Lulusan", "y", "0"),
                                         ("% Lulus Tepat Waktu", 0, "2%")))
    fig.update_xaxes(type="category")
    fig.update_yaxes(visible=False, range=[0, duration.lulusan.max() * 1.2] if not duration.empty else None)
    plot("duration", "Distribusi Lama Studi Mahasiswa", fig)

    fig = bubble_chart(
        summary, "rata_lama", "rata_ipk", "lulusan",
        [ORANGE if average > 8 else "#4186D4" for average in summary.rata_lama],
        "Lama Studi (Semester)", "IPK Akhir", size=45, detail_columns=["lulusan", "persen"],
        tooltip=chart_tooltip(("fakultas", "text"), ("Rata Lama Studi", "x", "2"),
                              ("Rata IPK Akhir", "y", "2"), ("Jumlah Lulusan", 0, "0"),
                              ("% Lulus Tepat Waktu", 1, "2%")),
    )
    fig.update_yaxes(dtick=.1)
    plot("scatter", "Lama Studi dan IPK Akhir AntarFakultas", fig,
         note="orange = lulus lebih dari 8 semester", grid_x=True, grid_y=True)

    grade = query("graduates", "tahun_kelulusan, predikat_kelulusan, " + GRADUATES, historical,
                  "tahun_kelulusan, predikat_kelulusan")
    predikats = ["Cum Laude", "Magna Cum Laude", "Memuaskan", "Sangat Memuaskan", "Summa Cum Laude"]
    fig = px.bar(grade, x="tahun_kelulusan", y="lulusan", color="predikat_kelulusan",
                 barmode="relative", text="lulusan",
                 color_discrete_sequence=["#2A9B91", "#E2A44E", "#A0AEC0", GRAD_BLUE, "#8056A8"],
                 category_orders={"predikat_kelulusan": predikats},
                 labels={"tahun_kelulusan": "Tahun Kelulusan", "lulusan": "Jumlah Lulusan"})
    fig.update_traces(
        texttemplate="%{text:.2s}", textposition="inside", insidetextanchor="middle",
        textfont_color="#FFFFFF", width=.58,
        meta=chart_tooltip(("tahun_kelulusan", "x"), ("Predikat Kelulusan", "series"),
                           ("Jumlah Lulusan", "y", "0")),
    )
    fig.update_layout(uniformtext=dict(minsize=12, mode="hide"))
    fig.update_xaxes(type="category", title=None)
    fig.update_yaxes(visible=False)
    plot("grade", "Komposisi Predikat Kelulusan per Tahun", fig, legend="bottom")


def main():
    st.set_page_config(page_title="Dashboard Akademik ITB", layout="wide")
    if not DB.is_file() and not DB.with_suffix(".sqlite3.gz").is_file():
        st.error("Basis data dashboard belum tersedia. Lihat README.md di paket proyek.")
        st.stop()
    requested_page = st.query_params.get("halaman", "")
    initial = NAV.index(requested_page) if requested_page in NAV else 0
    with st.container(key="powerbi-canvas"):
        with slot("logo"):
            st.image(str(ROOT / "logo-itb.png"), width=150)
        with slot("brand"):
            st.markdown("**DASHBOARD AKADEMIK INSTITUT TEKNOLOGI BANDUNG**")
        with slot("nav"):
            page = st.segmented_control(
                "Halaman", NAV, selection_mode="single", default=NAV[initial],
                key="page", label_visibility="collapsed", width="stretch",
                on_change=select_page,
            ) or NAV[initial]
        if requested_page != page:
            st.query_params["halaman"] = page
        st.session_state.active_page = page
        stylesheet = (ROOT / "dashboard.css").read_text(encoding="utf-8")
        header_y = {"Overview": 54, "Pendaftar": 55, "Aktif": 38, "Lulus": 52}[page]
        positions = {
            "logo": (42, max(3, header_y - 39), 154, 154),
            "brand": (216, header_y, 841, 32),
            "title": (214, header_y + 21, 841, 72),
            "nav": (1384, 14, 514, 60),
            **LAYOUT[page],
        }
        rules = []
        for name, (x, y, width, height) in positions.items():
            rules.append(f".st-key-slot-{name}{{left:{x}px;top:{y}px;width:{width}px;height:{height}px;}}")
        st.html(f"<style>{stylesheet}{''.join(rules)}</style>")
        dict(zip(NAV, (overview, admissions, active_students, graduates)))[page]()


def select_page():
    if st.session_state.page is None:
        st.session_state.page = st.session_state.active_page


if __name__ == "__main__":
    main()
