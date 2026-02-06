#!/usr/bin/env python3
# install.py - Автоматическая установка всех зависимостей OCR-приложения
import sys
import os
import subprocess
import platform
import shutil
from pathlib import Path


class DependencyInstaller:
    def __init__(self):
        self.os_name = platform.system().lower()
        self.is_admin = self.check_admin()
        print(f"🚀 Запуск установщика для {platform.system()} ({platform.machine()})\n")

    def check_admin(self):
        try:
            return os.geteuid() == 0
        except AttributeError:
            import ctypes
            return ctypes.windll.shell32.IsUserAnAdmin() != 0

    def run_cmd(self, cmd, shell=False, ignore_error=False):
        try:
            result = subprocess.run(
                cmd,
                shell=shell,
                capture_output=True,
                text=True,
                check=not ignore_error
            )
            return result.returncode == 0, result.stdout + result.stderr
        except Exception as e:
            return False, str(e)

    def install_python_deps(self):
        print("📦 Установка Python-зависимостей...")
        deps = [
            "pytesseract>=0.3.10",
            "Pillow>=9.0.0",
            "PySide6>=6.4.0",
            "opencv-python>=4.5.0"
        ]

        # Проверяем наличие pip
        success, _ = self.run_cmd([sys.executable, "-m", "pip", "--version"])
        if not success:
            print("⚠️  pip не найден. Пытаемся установить...")
            self.run_cmd([sys.executable, "-m", "ensurepip", "--upgrade"], ignore_error=True)

        # Обновляем pip
        self.run_cmd([sys.executable, "-m", "pip", "install", "--upgrade", "pip"], ignore_error=True)

        # Устанавливаем зависимости
        for dep in deps:
            print(f"  → {dep}")
            success, output = self.run_cmd(
                [sys.executable, "-m", "pip", "install", dep, "--quiet"],
                ignore_error=True
            )
            if not success:
                print(f"    ⚠️  Ошибка установки {dep}:\n{output[:200]}")
            else:
                print(f"    ✓ Установлен")

    def install_tesseract_windows(self):
        print("🖼️  Установка Tesseract OCR для Windows...")

        # Проверяем, установлен ли уже Tesseract
        if shutil.which("tesseract"):
            print("  ✓ Tesseract уже установлен")
            return True

        # Скачиваем установщик
        import urllib.request
        url = "https://digi.bib.uni-mannheim.de/tesseract/tesseract-ocr-w64-setup-5.3.3.20240509.exe"
        installer = Path("tesseract_installer.exe")

        print(f"  → Скачивание установщика ({url})...")
        try:
            urllib.request.urlretrieve(url, installer)
            print("  → Запуск установки (требуются права администратора)...")

            # Тихая установка с русским и английским языком
            cmd = [
                str(installer),
                '/S',  # Silent mode
                '/D=C:\\Program Files\\Tesseract-OCR'
            ]
            success, output = self.run_cmd(cmd, shell=True)

            if success:
                print("  ✓ Tesseract установлен")
                # Добавляем в PATH
                tess_path = r"C:\Program Files\Tesseract-OCR"
                if tess_path not in os.environ["PATH"]:
                    print(f"  → Добавление в PATH: {tess_path}")
                    subprocess.run([
                        "setx", "PATH",
                        f"{os.environ['PATH']};{tess_path}"
                    ], shell=True, capture_output=True)
                installer.unlink(missing_ok=True)
                return True
            else:
                print(f"  ✗ Ошибка установки:\n{output}")
                return False
        except Exception as e:
            print(f"  ✗ Ошибка скачивания: {e}")
            return False

    def install_tesseract_linux(self):
        print("🖼️  Установка Tesseract OCR для Linux...")

        pkg_managers = {
            "apt": ["sudo", "apt", "update"],
            "dnf": ["sudo", "dnf", "check-update"],
            "pacman": ["sudo", "pacman", "-Sy"]
        }

        # Определяем менеджер пакетов
        pm = None
        for name, cmd in pkg_managers.items():
            if shutil.which(name):
                pm = name
                break

        if not pm:
            print("  ⚠️  Не найден менеджер пакетов. Установите вручную:")
            print("     sudo apt install tesseract-ocr tesseract-ocr-rus tesseract-ocr-eng")
            return False

        # Устанавливаем зависимости
        packages = {
            "apt": [
                "tesseract-ocr",
                "tesseract-ocr-rus",
                "tesseract-ocr-eng",
                "tesseract-ocr-deu",
                "tesseract-ocr-fra"
            ],
            "dnf": [
                "tesseract",
                "tesseract-langpack-rus",
                "tesseract-langpack-eng"
            ],
            "pacman": [
                "tesseract",
                "tesseract-data-rus",
                "tesseract-data-eng"
            ]
        }

        print(f"  → Используется {pm}")
        for pkg in packages.get(pm, []):
            print(f"    → {pkg}")
            cmd = ["sudo", pm, "install", "-y", pkg]
            success, _ = self.run_cmd(cmd, ignore_error=True)
            if not success:
                print(f"    ⚠️  Не удалось установить {pkg}")

        print("  ✓ Tesseract установлен")
        return True

    def install_tesseract_macos(self):
        print("🖼️  Установка Tesseract OCR для macOS...")

        if not shutil.which("brew"):
            print("  ⚠️  Homebrew не найден. Установите его:")
            print(
                "     /bin/bash -c \"$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\"")
            return False

        # Устанавливаем Tesseract
        print("  → Установка tesseract...")
        success, _ = self.run_cmd(
            "brew install tesseract tesseract-lang",
            shell=True,
            ignore_error=True
        )

        # Устанавливаем русский язык
        print("  → Установка русского языка...")
        success_rus, _ = self.run_cmd(
            "brew install tesseract-rus",
            shell=True,
            ignore_error=True
        )

        print("  ✓ Tesseract установлен")
        return True

    def install_tesseract(self):
        if self.os_name == "windows":
            return self.install_tesseract_windows()
        elif self.os_name == "linux":
            return self.install_tesseract_linux()
        elif self.os_name == "darwin":
            return self.install_tesseract_macos()
        else:
            print(f"⚠️  Неизвестная ОС: {self.os_name}. Установите Tesseract вручную.")
            return False

    def verify_installation(self):
        print("\n🔍 Проверка установки...")

        # Проверка Python-зависимостей
        checks = {
            "PySide6": "from PySide6 import QtWidgets",
            "Pillow": "from PIL import Image",
            "pytesseract": "import pytesseract",
            "opencv": "import cv2"
        }

        for lib, test in checks.items():
            try:
                exec(test)
                print(f"  ✓ {lib}")
            except ImportError:
                print(f"  ✗ {lib} — НЕ УСТАНОВЛЕН")

        # Проверка Tesseract
        try:
            import pytesseract
            version = pytesseract.get_tesseract_version()
            langs = pytesseract.get_languages()
            print(f"  ✓ Tesseract {version}")
            print(f"    Доступные языки: {', '.join(langs[:5])}{'...' if len(langs) > 5 else ''}")
        except Exception as e:
            print(f"  ✗ Tesseract: {e}")
            print("    Совет: Перезапустите терминал после установки")

    def run(self):
        print("=" * 60)
        print("УСТАНОВЩИК ЗАВИСИМОСТЕЙ ДЛЯ OCR-ПРИЛОЖЕНИЯ")
        print("=" * 60 + "\n")

        # 1. Python зависимости
        self.install_python_deps()
        print()

        # 2. Tesseract OCR
        self.install_tesseract()
        print()

        # 3. Проверка
        self.verify_installation()

        print("\n" + "=" * 60)
        print("✅ Установка завершена!")
        print("=" * 60)
        print("\nЗапуск приложения:")
        print("  python ocr_gui.py")

        # Создаём файл-ярлык для запуска
        with open("run_ocr.bat" if self.os_name == "windows" else "run_ocr.sh", "w") as f:
            if self.os_name == "windows":
                f.write("@echo off\npython ocr_gui.py\npause")
            else:
                f.write("#!/bin/bash\npython3 ocr_gui.py\n")
                os.chmod("run_ocr.sh", 0o755)


if __name__ == "__main__":
    try:
        installer = DependencyInstaller()
        installer.run()
    except KeyboardInterrupt:
        print("\n\n⚠️  Установка прервана пользователем")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Критическая ошибка: {e}")
        sys.exit(1)