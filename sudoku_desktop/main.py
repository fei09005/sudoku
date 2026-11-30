"""數獨桌面版入口。執行：python main.py"""
import multiprocessing as mp


def main():
    mp.freeze_support()
    try:  # Windows 高 DPI：讓文字清晰，版面由程式依倍率縮放
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    from app import App
    App().run()


if __name__ == "__main__":
    main()
