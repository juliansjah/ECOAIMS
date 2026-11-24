
import os
import logging
import pandas as pd
from datetime import datetime
import matplotlib.pyplot as plt
from typing import Optional, Union

logger = logging.getLogger(__name__)

class OutputManager:
    """
    Manajer terpusat untuk menyimpan semua output pipeline.
    Memastikan konsistensi struktur folder dan logging.
    """
    
    def __init__(self, base_dir: str = "output"):
        self.base_dir = base_dir
        self.csv_dir = os.path.join(base_dir, "csv")
        self.img_dir = os.path.join(base_dir, "images")
        self.pdf_dir = os.path.join(base_dir, "pdf")
        self.logs_dir = os.path.join(base_dir, "logs")
        
        # Buat direktori jika belum ada
        for d in [self.csv_dir, self.img_dir, self.pdf_dir, self.logs_dir]:
            os.makedirs(d, exist_ok=True)
            
        # Setup File Handler untuk Logging
        log_file = os.path.join(self.logs_dir, f"pipeline_run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
        root = logging.getLogger()
        logs_dir_abs = os.path.abspath(self.logs_dir) + os.sep
        already_has_file_handler = any(
            isinstance(h, logging.FileHandler) and str(getattr(h, "baseFilename", "")).startswith(logs_dir_abs) for h in root.handlers
        )
        if not already_has_file_handler:
            file_handler = logging.FileHandler(log_file)
            file_handler.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
            root.addHandler(file_handler)
        
        logger.info(f"OutputManager initialized. Base directory: {os.path.abspath(base_dir)}")
        self.audit_file = os.path.join(self.logs_dir, "log.txt")

    def save_csv(self, df: pd.DataFrame, filename: str, index: bool = False, **kwargs) -> str:
        """
        Menyimpan DataFrame ke CSV.
        
        Args:
            df: DataFrame pandas.
            filename: Nama file (tanpa path, bisa dengan ekstensi .csv atau tidak).
            index: Simpan index atau tidak.
            
        Returns:
            Path absolut file yang disimpan.
        """
        if not filename.endswith('.csv'):
            filename += '.csv'
            
        filepath = os.path.join(self.csv_dir, filename)
        try:
            df.to_csv(filepath, index=index, **kwargs)
            logger.info(f"Disimpan CSV: {filepath} ({len(df)} baris)")
            self._audit("csv", filepath)
            return filepath
        except Exception as e:
            logger.error(f"Gagal menyimpan CSV {filename}: {str(e)}")
            raise e

    def save_plot(self, filename: str, dpi: int = 300, close: bool = True, **kwargs) -> str:
        """
        Menyimpan plot matplotlib saat ini ke file gambar.
        
        Args:
            filename: Nama file gambar.
            dpi: Resolusi gambar.
            close: Tutup plot setelah disimpan.
        """
        filepath = os.path.join(self.img_dir, filename)
        try:
            plt.savefig(filepath, dpi=dpi, bbox_inches='tight', **kwargs)
            logger.info(f"Disimpan Gambar: {filepath}")
            if close:
                plt.close()
            self._audit("image", filepath)
            return filepath
        except Exception as e:
            logger.error(f"Gagal menyimpan plot {filename}: {str(e)}")
            raise e

    def save_html(self, content: str, filename: str) -> str:
        """
        Menyimpan konten string (HTML) ke file.
        
        Args:
            content: String konten HTML.
            filename: Nama file.
        """
        if not filename.endswith('.html'):
            filename += '.html'
            
        filepath = os.path.join(self.img_dir, filename)
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)
            logger.info(f"Disimpan HTML: {filepath}")
            self._audit("html", filepath)
            return filepath
        except Exception as e:
            logger.error(f"Gagal menyimpan HTML {filename}: {str(e)}")
            raise e

    def get_path(self, type: str, filename: str) -> str:
        """Mendapatkan path lengkap untuk tipe file tertentu."""
        if type == 'csv':
            return os.path.join(self.csv_dir, filename)
        elif type == 'image':
            return os.path.join(self.img_dir, filename)
        elif type == 'pdf':
            return os.path.join(self.pdf_dir, filename)
        else:
            return os.path.join(self.base_dir, filename)

    def _audit(self, ftype: str, path: str):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        try:
            with open(self.audit_file, "a", encoding="utf-8") as f:
                f.write(f"{ts},{ftype},{os.path.abspath(path)}\n")
        except Exception:
            pass
