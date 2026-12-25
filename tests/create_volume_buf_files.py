import os
import time
from pathlib import Path


def create_test_buffer_files(
    buffer_dir: str | Path | None = None,
    total_mb: float = 10.0,
    files_count: int = 10,
    old_files_ratio: float = 0.7,
    old_days: int = 200,
):
    """Создаёт тестовые буферные файлы указанного объёма (часть старых, часть свежих)."""
    if buffer_dir is None:
        local_app_data = os.getenv("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local"))
        buffer_dir = Path(local_app_data) / "Installation_Controller" / "buf_files"
    else:
        buffer_dir = Path(buffer_dir)

    buffer_dir.mkdir(parents=True, exist_ok=True)

    total_bytes = int(total_mb * (1024 ** 2))
    file_size = total_bytes // files_count
    old_count = int(files_count * old_files_ratio)
    old_timestamp = time.time() - (old_days * 86400)

    # Блок текста (1 КБ) для быстрой записи
    chunk = ("0.001\t1.2345\t5.6789\t298.15\tOK\n" * 32).encode("utf-8")[:1024]

    for i in range(files_count):
        is_old = i < old_count
        prefix = "test_old" if is_old else "test_new"
        file_path = buffer_dir / f"{prefix}_buf_{i:02d}.txt"

        with open(file_path, "wb") as f:
            written = 0
            while written < file_size:
                to_write = min(len(chunk), file_size - written)
                f.write(chunk[:to_write])
                written += to_write

        if is_old:
            # Ставим дату изменения в прошлое (старше max_age_days)
            os.utime(file_path, (old_timestamp, old_timestamp))

    print(
        f"Создано {files_count} файлов (~{total_mb} МБ) в {buffer_dir}\n"
        f"Из них старых ({old_days} дн.): {old_count} шт., свежих: {files_count - old_count} шт."
    )


if __name__ == "__main__":
    create_test_buffer_files(total_mb=600.0, files_count=10)