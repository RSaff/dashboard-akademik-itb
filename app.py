import gzip
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots


ROOT = Path(__file__).resolve().parent
DB = ROOT / "dashboard.sqlite3"
NAV = ("Overview", "Pendaftar", "Aktif", "Lulus")
BLUE = "#4F79B7"
GRAD_BLUE = "#416DA7"
FACULTY_COLORS = [
    "#118DFF", "#12239E", "#E66C37", "#6B007B", "#E044A7", "#744EC2",
    "#D9B300", "#D64550", "#197278", "#1AAB40", "#15C6F4", "#4092FF",
    "#FFA058", "#BE5DC9", "#F472D0", "#B5A1FF",
]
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
    return f"{value:,.{digits}f}".translate(str.maketrans({",": ".", ".": ","}))


def percent(numerator, denominator):
    if not denominator or pd.isna(denominator):
        return "N/A"
    return number(100 * numerator / denominator, 2) + "%"


def metrics(items, panel="standard"):
    with st.container(key=f"kpi-{panel}"):
        for column, (label, value) in zip(st.columns(len(items)), items):
            column.metric(label, value, border=True)


def subtitle(title):
    st.markdown(f"#### {title}")


def plot(title, figure, height=245):
    show_legend = len(figure.data) > 1
    figure.update_layout(
        height=height,
        margin=dict(t=44 if show_legend else 5, b=8, l=6, r=6),
        font=dict(family="Segoe UI, Arial, sans-serif", size=11, color="#40546D"),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        legend=dict(orientation="h", yanchor="bottom", y=1.025, x=0, title_text="",
                    font=dict(size=10), maxheight=39),
        hoverlabel=dict(namelength=-1),
    )
    figure.update_xaxes(automargin=True, gridcolor="#E8EEF6", zerolinecolor="#D5E0ED")
    figure.update_yaxes(automargin=True, gridcolor="#E8EEF6", zerolinecolor="#D5E0ED")
    with st.container(border=True, key=f"visual-{title}"):
        subtitle(title)
        st.plotly_chart(figure, width="stretch", config={"displaylogo": False}, key=title, theme=None)


def combo(title, data, x, count, rate, count_label, rate_label, colors, *, height=245):
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_bar(x=data[x], y=data[count], name=count_label, marker_color=colors[0])
    fig.add_scatter(
        x=data[x], y=data[rate], name=rate_label, mode="lines+markers",
        line=dict(color=colors[1], width=2.5), secondary_y=True,
    )
    fig.update_xaxes(type="category")
    fig.update_yaxes(title_text=count_label, rangemode="tozero", secondary_y=False)
    fig.update_yaxes(title_text=rate_label, ticksuffix="%", range=[0, 100], secondary_y=True)
    plot(title, fig, height=height)


def faculty_filter(table):
    return ("fakultas", st.multiselect("Fakultas/Sekolah", options(table, "fakultas")))


def report_filters(title, count, *, title_width=4):
    with st.container(key="report-filters"):
        label, *filters = st.columns([title_width] + [2] * count, vertical_alignment="center")
        label.header(title)
        return filters


def overview():
    first, second, third, fourth = report_filters("Overview Eksekutif", 4, title_width=6)
    years = options("admissions", "tahun_penerimaan")
    graduation_years = options("graduates", "tahun_kelulusan")
    semesters = options("academic", "semester_akademik")
    with first:
        intake = st.selectbox("Tahun penerimaan", years, index=len(years) - 1)
    with second:
        semester = st.selectbox("Semester akademik", semesters, index=len(semesters) - 1)
    with third:
        faculty = faculty_filter("admissions")
    with fourth:
        graduation = st.selectbox("Tahun kelulusan", graduation_years, index=len(graduation_years) - 1)

    intake_filters = (faculty, ("tahun_penerimaan", [intake]))
    current_filters = (faculty, ("semester_akademik", [semester]))
    grad_filters = (faculty, ("tahun_kelulusan", [graduation]))
    a = query("admissions", ADMISSIONS, intake_filters).iloc[0]
    b = query("academic", ACADEMIC, current_filters).iloc[0]
    c = query("graduates", GRADUATES, grad_filters).iloc[0]
    for column, label, items in zip(
        st.columns(3),
        ("Masuk", "Belajar", "Lulus"),
        (
            [("Daftar ulang", number(a.daftar_ulang)), ("Tingkat diterima", percent(a.diterima, a.aplikasi))],
            [("Mahasiswa aktif", number(b.aktif)), ("Di bawah target SKS", percent(b.kurang_sks, b.aktif))],
            [("Jumlah lulusan", number(c.lulusan)), ("Lulus tepat waktu", number(c.tepat_waktu))],
        ),
    ):
        with column, st.container(border=True, key=f"journey-{label.lower()}"):
            subtitle(label)
            metrics(items, panel=label.lower())

    fa = query("admissions", "fakultas, " + ADMISSIONS, intake_filters, "fakultas")
    fb = query("academic", "fakultas, " + ACADEMIC, current_filters, "fakultas")
    fc = query("graduates", "fakultas, " + GRADUATES, grad_filters, "fakultas")
    score = fa.merge(fb[["fakultas", "aktif", "kurang_sks"]], on="fakultas", how="outer")
    score = score.merge(fc[["fakultas", "lulusan", "tepat_waktu", "rata_ipk"]], on="fakultas", how="outer")
    score["Tingkat diterima"] = ratio(score.diterima, score.aplikasi)
    score["Di bawah target SKS"] = ratio(score.kurang_sks, score.aktif)
    score["Lulus tepat waktu"] = ratio(score.tepat_waktu, score.lulusan)
    score = score.rename(columns={"fakultas": "Fakultas/Sekolah", "rata_ipk": "Rata-rata IPK akhir"})
    score = score[["Fakultas/Sekolah", "Tingkat diterima", "Di bawah target SKS",
                   "Lulus tepat waktu", "Rata-rata IPK akhir"]]
    display = score.style.format(
        {**dict.fromkeys(score.columns[1:4], "{:.1f}%"), "Rata-rata IPK akhir": "{:.2f}"},
        na_rep="N/A",
    )
    for field, color in zip(score.columns[1:], ("#d8eafa", "#f6d9c6", "#cdeee4", "#d8eafa")):
        if not score.empty:
            median = score[field].median()
            display = display.map(
                lambda value: f"background-color: {color}; color: #183047"
                if pd.notna(value) and value >= median else "",
                subset=[field],
            )
    with st.container(border=True, key="scorecard"):
        subtitle("Scorecard Lintas Fakultas/Sekolah")
        st.dataframe(display, hide_index=True, width="stretch", height=430)


def admissions():
    cols = report_filters("Mahasiswa Pendaftar", 5)
    with cols[0]:
        years = st.multiselect("Tahun penerimaan", options("admissions", "tahun_penerimaan"))
    with cols[1]:
        faculty = faculty_filter("admissions")
    with cols[2]:
        program = st.multiselect(
            "Program studi pilihan", options("admissions", "program_studi_pilihan", (faculty,))
        )
    with cols[3]:
        admission_route = st.multiselect("Jalur masuk", options("admissions", "jalur_masuk"))
    with cols[4]:
        province = st.multiselect("Provinsi asal", options("admissions", "provinsi_asal"))
    base = (faculty, ("program_studi_pilihan", program), ("jalur_masuk", admission_route),
            ("provinsi_asal", province))
    filters = (*base, ("tahun_penerimaan", years))
    totals = query("admissions", ADMISSIONS, filters).iloc[0]
    routes = query("admissions", "skema_penerimaan, " + ADMISSIONS, filters, "skema_penerimaan")
    registered = routes.set_index("skema_penerimaan").daftar_ulang
    metrics([
        ("Aplikasi", number(totals.aplikasi)),
        ("Diterima", number(totals.diterima)),
        ("Daftar ulang", number(totals.daftar_ulang)),
        ("Tingkat diterima", percent(totals.diterima, totals.aplikasi)),
        ("Daftar ulang langsung prodi", number(registered.get("Langsung Prodi", 0))),
        ("Daftar ulang melalui fakultas/sekolah", number(registered.get("Melalui Fakultas/Sekolah", 0))),
    ])

    left, middle, right = st.columns(3)
    trend = query("admissions", "tahun_penerimaan, " + ADMISSIONS, filters, "tahun_penerimaan")
    baseline = query("admissions", ADMISSIONS, (*base, ("tahun_penerimaan", [2020]))).iloc[0]
    with left:
        fig = go.Figure()
        for field, label, color in zip(("aplikasi", "diterima", "daftar_ulang"),
                                       ("Aplikasi", "Diterima", "Daftar ulang"),
                                       ("#2469B4", "#19876A", "#169F9A")):
            if pd.notna(baseline[field]) and baseline[field] > 0:
                fig.add_scatter(
                    x=trend.tahun_penerimaan, y=trend[field] / baseline[field] * 100,
                    customdata=trend[field], name=label, mode="lines+markers", line_color=color,
                    hovertemplate="%{x} · Indeks %{y:.1f}<br>Jumlah: %{customdata:,}",
                )
        fig.update_xaxes(type="category", title_text="Tahun penerimaan")
        fig.update_yaxes(title_text="Indeks")
        if not len(fig.data):
            subtitle("Perkembangan Penerimaan (2020 = 100)")
            st.info("Pilihan filter ini tidak memiliki data pembanding tahun 2020.")
        else:
            fig.add_hline(y=100, line_dash="dot", line_color="#7992AA")
            plot("Perkembangan Penerimaan (2020 = 100)", fig)
    with middle:
        summary = query("admissions", "fakultas, " + ADMISSIONS, filters, "fakultas")
        summary["tingkat"] = ratio(summary.diterima, summary.aplikasi)
        fig = px.bar(summary.sort_values("tingkat"), x="tingkat", y="fakultas",
                     hover_data=["aplikasi", "diterima"], color_discrete_sequence=[BLUE],
                     labels={"tingkat": "Tingkat diterima", "fakultas": "Fakultas/Sekolah"})
        fig.update_xaxes(ticksuffix="%")
        plot("Tingkat Diterima Berdasarkan Fakultas", fig)

    geo = query("admissions", "provinsi_asal, " + ADMISSIONS, filters, "provinsi_asal",
                "HAVING SUM(status_daftar_ulang)>0 ORDER BY daftar_ulang DESC, provinsi_asal LIMIT 10")
    with right:
        fig = px.bar(geo.iloc[::-1], x="daftar_ulang", y="provinsi_asal", hover_data=["aplikasi", "diterima"],
                     color_discrete_sequence=[BLUE],
                     labels={"provinsi_asal": "Provinsi", "daftar_ulang": "Daftar ulang"})
        plot("Top 10 Provinsi Asal Mahasiswa Daftar Ulang", fig)
    left, middle, right = st.columns(3)
    with left:
        gender = query("admissions", "fakultas, gender, " + ADMISSIONS, filters, "fakultas, gender",
                       "HAVING SUM(status_daftar_ulang)>0")
        denom = gender.groupby("fakultas").daftar_ulang.transform("sum")
        gender["persen"] = ratio(gender.daftar_ulang, denom)
        fig = px.bar(gender, x="persen", y="fakultas", color="gender", hover_data=["daftar_ulang"],
                     color_discrete_sequence=["#3D68A9", "#D8E4F2"],
                     labels={"persen": "Komposisi", "fakultas": "Fakultas/Sekolah", "gender": "Gender"})
        fig.update_xaxes(ticksuffix="%", range=[0, 100])
        plot("Komposisi Gender Mahasiswa Baru", fig)

    with middle:
        deciles = query("admissions", "desil_ekonomi, " + ADMISSIONS, filters, "desil_ekonomi",
                        "HAVING desil_ekonomi BETWEEN 1 AND 10 ORDER BY desil_ekonomi")
        deciles["persen"] = ratio(
            deciles.daftar_ulang, pd.Series(deciles.daftar_ulang.sum(), index=deciles.index)
        )
        fig = px.bar(deciles, x="desil_ekonomi", y="persen", hover_data=["daftar_ulang"],
                     labels={"desil_ekonomi": "Desil ekonomi", "persen": "Daftar ulang"},
                     color_discrete_sequence=[BLUE])
        fig.update_yaxes(ticksuffix="%")
        fig.update_xaxes(dtick=1)
        plot("Distribusi Desil Ekonomi Mahasiswa Daftar Ulang", fig)
    with right:
        ukt = query("admissions", "jalur_masuk, kategori_ukt, " + ADMISSIONS, filters,
                    "jalur_masuk, kategori_ukt", "HAVING kategori_ukt GLOB 'UKT [1-8]'")
        ukt["persen"] = ratio(ukt.daftar_ulang, ukt.groupby("jalur_masuk").daftar_ulang.transform("sum"))
        matrix = ukt.pivot(index="jalur_masuk", columns="kategori_ukt", values="persen")
        heatmap("Kategori UKT Menurut Jalur Masuk", matrix, "Jalur masuk", "Kategori UKT")


def heatmap(title, matrix, y_label, x_label, scale=None):
    if matrix.empty:
        subtitle(title)
        st.info("Tidak ada data untuk kombinasi filter ini.")
        return
    fig = go.Figure(go.Heatmap(
        x=matrix.columns.astype(str), y=matrix.index, z=matrix.to_numpy(),
        texttemplate="%{z:.1f}%", colorscale=scale or ["#EAF2FA", "#3F73B5"], zmin=0, hoverongaps=False,
        colorbar=dict(ticksuffix="%"),
        hovertemplate="%{y} · %{x}<br>%{z:.1f}%<extra></extra>",
    ))
    fig.update_xaxes(title_text=x_label, type="category")
    fig.update_yaxes(title_text=y_label, autorange="reversed")
    plot(title, fig)


def active_students():
    cols = report_filters("Mahasiswa Aktif", 4, title_width=6)
    with cols[0]:
        semesters = options("academic", "semester_akademik")
        semester = st.selectbox("Semester akademik", semesters, index=len(semesters) - 1)
    with cols[3]:
        cohorts = st.multiselect("Angkatan", options("academic", "angkatan"))
    with cols[1]:
        faculty = faculty_filter("academic")
    with cols[2]:
        program = st.multiselect("Program studi", options("academic", "program_studi", (faculty,)))
    selection = (faculty, ("angkatan", cohorts), ("program_studi", program))
    current = (*selection, ("semester_akademik", [semester]))
    total = query("academic", ACADEMIC, current).iloc[0]
    summary, comparison = st.columns([3, 1])
    with comparison:
        faculty_stats = query("academic", "fakultas, " + ACADEMIC, current, "fakultas", "HAVING SUM(is_aktif)>0")
        faculty_stats["persen"] = ratio(faculty_stats.kurang_sks, faculty_stats.aktif)
        fig = px.scatter(
            faculty_stats, x="rata_ipk", y="persen", color="fakultas", size="aktif",
            hover_data=["aktif", "kurang_sks"], size_max=42, color_discrete_sequence=FACULTY_COLORS,
            labels={"rata_ipk": "Rata-rata IPK aktif", "persen": "Di bawah target SKS",
                    "fakultas": "Fakultas/Sekolah", "aktif": "Mahasiswa aktif",
                    "kurang_sks": "Jumlah di bawah target"},
        )
        fig.update_yaxes(ticksuffix="%")
        plot("IPK dan Kesenjangan SKS Menurut Fakultas", fig, height=341)
    with summary:
        metrics([
            ("Mahasiswa aktif", number(total.aktif)),
            ("Rata-rata IPK aktif", number(total.rata_ipk, 2)),
            ("Di bawah target SKS", percent(total.kurang_sks, total.aktif)),
            ("Melewati masa studi, belum lulus", number(total.melewati)),
        ], panel="active")
        status_panel, trend_panel = st.columns([1, 2])
    with status_panel:
        status = query("academic", "status_akademik, COUNT(DISTINCT id_mahasiswa) AS jumlah", current,
                       "status_akademik", "ORDER BY jumlah")
        fig = px.bar(status, x="jumlah", y="status_akademik", text_auto=",",
                     labels={"status_akademik": "Status akademik", "jumlah": "Mahasiswa"})
        fig.update_traces(marker_color=[BLUE if item == "Aktif" else "#9CA3AF"
                                        for item in status.status_akademik])
        plot("Distribusi Status Akademik Mahasiswa", fig)
    with trend_panel:
        trend = query("academic", "semester_akademik, urutan_periode, " + ACADEMIC, selection,
                      "urutan_periode, semester_akademik", "ORDER BY urutan_periode")
        trend["persen"] = ratio(trend.kurang_sks, trend.aktif)
        combo("Tren Mahasiswa Aktif dan Kesenjangan SKS", trend, "semester_akademik",
              "aktif", "persen", "Mahasiswa aktif", "Di bawah target SKS", (BLUE, "#DDA451"))
    heatmap_panel, monitoring_panel = st.columns([1, 2.3])
    with heatmap_panel:
        gaps = query("academic", "fakultas, angkatan, " + ACADEMIC, current, "fakultas, angkatan",
                     "HAVING angkatan NOT IN (2017, 2018) AND SUM(is_aktif)>0")
        gaps["persen"] = ratio(gaps.kurang_sks, gaps.aktif)
        heatmap("Kesenjangan SKS Menurut Fakultas dan Angkatan",
                gaps.pivot(index="fakultas", columns="angkatan", values="persen"),
                "Fakultas/Sekolah", "Angkatan", ["#F8E9E2", "#D97745"])
    with monitoring_panel, st.container(border=True, key="monitoring"):
        monitoring_table(semester, current)


def monitoring_table(semester, current):
    subtitle("Monitoring Mahasiswa Prioritas")
    st.caption(f"Semester {semester} · Diurutkan dari kekurangan SKS terbesar.")
    left, center, right = st.columns([2, 2, 1])
    with left:
        student_id = st.text_input("Cari ID mahasiswa").strip()
    with center:
        study_status = st.selectbox(
            "Status masa studi", [None, *options("academic", "status_masa_studi")],
            format_func=lambda value: value or "Semua status",
        )
    with right:
        priority = st.toggle("Di bawah target SKS", value=True)
    monitoring = (*current, ("is_aktif", [1]), ("is_di_bawah_target", [1] if priority else []),
                  ("status_masa_studi", [study_status] if study_status else []))
    table = query(
        "academic", "id_mahasiswa, program_studi, angkatan, ipk, sks_kumulatif, "
        "target_sks, selisih_sks, status_masa_studi",
        monitoring, tail="ORDER BY selisih_sks, id_mahasiswa",
    )
    if student_id:
        table = table[table.id_mahasiswa.str.contains(student_id, case=False, regex=False)]
    st.caption(f"{number(len(table))} mahasiswa")
    st.dataframe(table.set_axis(
        ["ID Mahasiswa", "Program Studi", "Angkatan", "IPK", "SKS Kumulatif",
         "Target SKS", "Selisih SKS", "Status Masa Studi"], axis=1,
    ), hide_index=True, width="stretch", column_config={"IPK": st.column_config.NumberColumn(format="%.2f")})


def graduates():
    cols = report_filters("Mahasiswa Lulus", 4, title_width=6)
    with cols[0]:
        years = options("graduates", "tahun_kelulusan")
        selected_years = st.multiselect("Tahun kelulusan", years, default=years[-2:])
    with cols[3]:
        cohorts = st.multiselect("Angkatan", options("graduates", "angkatan"))
    with cols[1]:
        faculty = faculty_filter("graduates")
    with cols[2]:
        program = st.multiselect("Program studi", options("graduates", "program_studi", (faculty,)))
    base = (("tahun_kelulusan", selected_years), ("angkatan", cohorts))
    filters = (*base, faculty, ("program_studi", program))
    total = query("graduates", GRADUATES, filters).iloc[0]
    metrics([
        ("Jumlah lulusan", number(total.lulusan)),
        ("Lulus tepat waktu", percent(total.tepat_waktu, total.lulusan)),
        ("Rata-rata lama studi (semester)", number(total.rata_lama, 1)),
        ("Rata-rata IPK akhir", number(total.rata_ipk, 2)),
    ])

    left, middle, right = st.columns(3)
    with right:
        duration = query("graduates", "lama_studi_semester, " + GRADUATES, filters, "lama_studi_semester")
        duration["persen"] = ratio(duration.tepat_waktu, duration.lulusan)
        fig = px.bar(duration, x="lama_studi_semester", y="lulusan", hover_data={"persen": ":.1f"},
                     color_discrete_sequence=[GRAD_BLUE],
                     labels={"lama_studi_semester": "Lama studi (semester)", "lulusan": "Lulusan",
                             "persen": "Tepat waktu (%)"})
        fig.update_xaxes(dtick=1)
        plot("Distribusi Lama Studi Mahasiswa", fig)
    with left:
        trend = query("graduates", "tahun_kelulusan, " + GRADUATES, filters, "tahun_kelulusan")
        trend["persen"] = ratio(trend.tepat_waktu, trend.lulusan)
        combo("Tren Kelulusan dan Ketepatan Waktu", trend, "tahun_kelulusan",
              "lulusan", "persen", "Jumlah lulusan", "Lulus tepat waktu", (GRAD_BLUE, "#E08A44"))

    summary = query("graduates", "fakultas, " + GRADUATES, filters, "fakultas")
    summary["persen"] = ratio(summary.tepat_waktu, summary.lulusan)
    benchmark = query("graduates", GRADUATES, base).iloc[0]
    benchmark_rate = 100 * benchmark.tepat_waktu / benchmark.lulusan if benchmark.lulusan else None
    summary["Selisih"] = summary.persen - benchmark_rate if benchmark_rate is not None else float("nan")
    with middle:
        summary["Posisi"] = summary.Selisih.ge(0).map({True: "Di atas atau setara", False: "Di bawah"})
        fig = px.bar(summary.sort_values("Selisih"), x="Selisih", y="fakultas", color="Posisi",
                     color_discrete_map={"Di atas atau setara": "#347D72", "Di bawah": "#C97765"},
                     hover_data={"persen": ":.1f", "lulusan": True},
                     labels={"fakultas": "Fakultas/Sekolah", "persen": "Tepat waktu (%)", "lulusan": "Lulusan"})
        fig.add_vline(x=0, line_color="#7992AA")
        fig.update_xaxes(title_text="Selisih (poin persentase)")
        plot("Selisih Kelulusan Tepat Waktu terhadap ITB", fig)
        st.caption(f"Pembanding ITB: {percent(benchmark.tepat_waktu, benchmark.lulusan)} tepat waktu.")
    left, right = st.columns(2)
    with left:
        fig = px.scatter(summary, x="rata_lama", y="rata_ipk", size="lulusan", color="fakultas",
                         hover_data={"persen": ":.1f"}, size_max=42, color_discrete_sequence=FACULTY_COLORS,
                         labels={"rata_lama": "Rata-rata lama studi (semester)", "rata_ipk": "Rata-rata IPK akhir",
                                 "fakultas": "Fakultas/Sekolah", "lulusan": "Lulusan",
                                 "persen": "Tepat waktu (%)"})
        plot("Lama Studi dan IPK Akhir AntarFakultas", fig)

    with right:
        grade = query("graduates", "tahun_kelulusan, predikat_kelulusan, " + GRADUATES, filters,
                      "tahun_kelulusan, predikat_kelulusan")
        predikats = ["Memuaskan", "Sangat Memuaskan", "Cum Laude", "Magna Cum Laude", "Summa Cum Laude"]
        fig = px.bar(grade, x="tahun_kelulusan", y="lulusan", color="predikat_kelulusan",
                     color_discrete_sequence=["#A0AEC0", GRAD_BLUE, "#2A9B91", "#E2A44E", "#8056A8"],
                     category_orders={"predikat_kelulusan": predikats},
                     labels={"tahun_kelulusan": "Tahun kelulusan", "lulusan": "Lulusan"})
        fig.update_xaxes(type="category")
        plot("Komposisi Predikat Kelulusan per Tahun", fig)


def main():
    st.set_page_config(page_title="Dashboard Akademik ITB", layout="wide")
    stylesheet = (ROOT / "dashboard.css").read_text(encoding="utf-8")
    st.html(f"<style>{stylesheet}</style>")
    if not DB.is_file() and not DB.with_suffix(".sqlite3.gz").is_file():
        st.error("Basis data dashboard belum tersedia. Lihat README.md di paket proyek.")
        st.stop()
    requested_page = st.query_params.get("halaman", "")
    initial = NAV.index(requested_page) if requested_page in NAV else 0
    with st.container(key="report-header"):
        logo, title, navigation = st.columns([1, 7, 7], vertical_alignment="center")
        logo.image(str(ROOT / "logo-itb.png"), width=62)
        with title:
            st.markdown("**DASHBOARD AKADEMIK INSTITUT TEKNOLOGI BANDUNG**")
            st.caption("Prototipe evaluasi · Data sintetis · Periode 2020–2025")
        with navigation:
            page = st.segmented_control(
                "Halaman", NAV, selection_mode="single", default=NAV[initial],
                key="page", label_visibility="collapsed",
            ) or NAV[initial]
    if requested_page != page:
        st.query_params["halaman"] = page
    dict(zip(NAV, (overview, admissions, active_students, graduates)))[page]()


if __name__ == "__main__":
    main()
