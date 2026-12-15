"""Build the dashboard database from the project's synthetic CSV exports."""

import argparse
import csv
import sqlite3
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent
TABLES = {
    "fact_pendaftaran": (
        "admissions",
        """tahun_penerimaan:int fakultas program_studi_pilihan jalur_masuk provinsi_asal
        gender desil_ekonomi:int kategori_ukt skema_penerimaan jumlah_pendaftaran:int
        status_diterima:int status_daftar_ulang:int""",
    ),
    "fact_akademik_semester": (
        "academic",
        """id_mahasiswa semester_akademik urutan_periode:int angkatan:int fakultas program_studi
        status_akademik ipk:float sks_kumulatif:int target_sks:int selisih_sks:int
        status_masa_studi jumlah_mahasiswa:int is_aktif:int is_di_bawah_target:int
        is_melewati_masa_studi_belum_lulus:int""",
    ),
    "fact_kelulusan": (
        "graduates",
        """tahun_kelulusan:int angkatan:int fakultas program_studi ipk_akhir:float
        lama_studi_semester:int kategori_kelulusan predikat_kelulusan jumlah_lulusan:int""",
    ),
}
TYPES = {"int": ("INTEGER", int), "float": ("REAL", float)}


def import_table(db, path, name, spec):
    columns = [field.partition(":") for field in spec.split()]
    names = [column for column, _, _ in columns]
    converters = [TYPES.get(kind, ("TEXT", str)) for _, _, kind in columns]
    schema = ", ".join(f"{column} {kind}" for column, (kind, _) in zip(names, converters))
    slots = ", ".join("?" for _ in columns)
    db.execute(f"CREATE TABLE {name} ({schema})")
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        db.executemany(
            f"INSERT INTO {name} VALUES ({slots})",
            (
                tuple(
                    convert(row[column]) if row[column] != "" else None
                    for column, (_, convert) in zip(names, converters)
                )
                for row in rows
            ),
        )


def build(project, output):
    temporary = output.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    try:
        db = sqlite3.connect(temporary)
        try:
            for filename, (table, spec) in TABLES.items():
                import_table(db, project / "data_powerbi" / (filename + ".csv"), table, spec)

            # Identical filter/visual dimensions can be aggregated without losing counts.
            db.executescript(
                """CREATE TABLE admissions_grouped AS
                SELECT tahun_penerimaan, fakultas, program_studi_pilihan, jalur_masuk,
                       provinsi_asal, gender, desil_ekonomi, kategori_ukt, skema_penerimaan,
                       SUM(jumlah_pendaftaran) AS jumlah_pendaftaran,
                       SUM(status_diterima) AS status_diterima,
                       SUM(status_daftar_ulang) AS status_daftar_ulang
                FROM admissions GROUP BY 1,2,3,4,5,6,7,8,9;
                DROP TABLE admissions;
                ALTER TABLE admissions_grouped RENAME TO admissions;
                CREATE INDEX admissions_year ON admissions(tahun_penerimaan, fakultas);
                CREATE INDEX academic_period ON academic(urutan_periode, fakultas);
                CREATE INDEX graduates_year ON graduates(tahun_kelulusan, fakultas);
                """
            )
            db.execute("VACUUM")
            if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise RuntimeError("Database dashboard gagal diverifikasi.")
        finally:
            db.close()
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)

    with ZipFile(next(project.glob("*.pbix"))) as report:
        logo = next(name for name in report.namelist() if "/logo-itb-small" in name)
        (output.parent / "logo-itb.png").write_bytes(report.read(logo))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    build(parser.parse_args().project, ROOT / "dashboard.sqlite3")
