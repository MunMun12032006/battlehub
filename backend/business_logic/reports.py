import csv
import io
import json
from abc import ABC, abstractmethod


class IReportGenerator(ABC):
    @abstractmethod
    def generate(self, data: dict) -> str:
        ...


class IDataExporter(ABC):
    @abstractmethod
    def export(self, rows: list[dict]) -> str:
        ...


class TournamentSummaryReport(IReportGenerator):
    def generate(self, data: dict) -> str:
        return (
            f"Laporan Turnamen: {data['name']}\n"
            f"Status: {data['status']}\n"
            f"Peserta: {data['participants']}\n"
            f"Match terverifikasi: {data['matches_verified']}/{data['matches_total']}"
        )


class CsvExporter(IDataExporter):
    def export(self, rows: list[dict]) -> str:
        if not rows:
            return ""
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
        return buf.getvalue()


class JsonExporter(IDataExporter):
    def export(self, rows: list[dict]) -> str:
        return json.dumps(rows, ensure_ascii=False)