"""Entry point for G-Launcher."""

from splash import SplashScreen
from ui import GLauncherApp


def main() -> None:
    app = GLauncherApp()
    app.withdraw()

    def show_main() -> None:
        app.attributes("-alpha", 0.0)
        app.deiconify()
        app.lift()
        app.focus_force()

        def fade_in(step: int = 1) -> None:
            alpha = min(1.0, step / 10.0)
            app.attributes("-alpha", alpha)
            if step < 10:
                app.after(16, lambda: fade_in(step + 1))

        fade_in()

    SplashScreen(app, on_complete=show_main)
    app.mainloop()


if __name__ == "__main__":
    main()
