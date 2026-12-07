using RoboOSImager.Plugins;

namespace RoboOSImager.Providers;

public sealed class ProviderRegistry
{
    private readonly List<IFlashProvider> _providers;

    public ProviderRegistry(IEnumerable<IFlashProvider> providers)
    {
        _providers = providers.ToList();
    }

    // Built-in providers, then external process plugins. A plugin whose id
    // matches a built-in provider replaces it.
    public static ProviderRegistry CreateDefault()
    {
        var providers = new List<IFlashProvider>
        {
            new RockchipFlashProvider(),
            new SdImageWriterProvider(),
        };

        foreach (var plugin in PluginLoader.Discover())
        {
            var provider = OperatingSystem.IsWindows() &&
                           plugin.Id.Equals("generic-bmaptool", StringComparison.OrdinalIgnoreCase)
                ? new NativeBmapProvider(plugin)
                : plugin;

            var existing = providers.FindIndex(p => p.Id == plugin.Id);
            if (existing >= 0)
                providers[existing] = provider;
            else
                providers.Add(provider);
        }

        return new ProviderRegistry(providers);
    }

    public IReadOnlyList<IFlashProvider> All => _providers;

    public IFlashProvider Get(string id) =>
        _providers.FirstOrDefault(p => p.Id == id)
        ?? throw new InvalidOperationException($"no provider with id '{id}'");
}
