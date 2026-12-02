using Avalonia;

namespace RoboOSImager;

internal static class Program
{
    [STAThread]
    public static int Main(string[] args)
    {
        if (args.Length > 0 && (args[0] is "--version" or "-v" or "version"))
        {
            Console.WriteLine($"roboparty-imager {AppInfo.Version}");
            return 0;
        }

        if (args.Length > 0 && (args[0] == "--cli" || args[0] == "cli"))
            return Cli.Run(args[1..]);

        BuildAvaloniaApp().StartWithClassicDesktopLifetime(args);
        return 0;
    }

    public static AppBuilder BuildAvaloniaApp() =>
        AppBuilder.Configure<App>()
            .UsePlatformDetect()
            .WithInterFont()
            .LogToTrace();
}
