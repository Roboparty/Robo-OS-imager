using RoboOSImager.Providers;

namespace RoboOSImager.Plugins;

internal static class PluginForms
{
    public static IReadOnlyList<ModeSpec> Build(PluginManifest manifest)
    {
        // Fallback "*" defaults so the GUI pre-fills per-plugin internal fields
        // (partition/loader/address/...) even when each field has no own default.
        IReadOnlyDictionary<string, string>? wild = null;
        if (manifest.DeviceDefaults is { Count: > 0 } dd && dd.TryGetValue("*", out var w))
            wild = w;

        if (manifest.Forms is { Count: > 0 })
        {
            return manifest.Forms.Select(form => new ModeSpec(
                string.IsNullOrEmpty(form.Id) ? "default" : form.Id,
                form.Label ?? form.Id,
                (form.Fields ?? new List<PluginField>()).Select(f => ToFieldSpec(f, wild)).ToList()))
                .ToList();
        }

        // Fallback: a single image field per mode.
        return manifest.Modes
            .Select(mode => new ModeSpec(mode, mode, new[]
            {
                new FieldSpec("image", "Image", FieldKind.File,
                    Required: !mode.Contains("erase", StringComparison.OrdinalIgnoreCase)),
            }))
            .ToList();
    }

    private static FieldSpec ToFieldSpec(PluginField field, IReadOnlyDictionary<string, string>? wild)
    {
        var def = field.Default;
        if (string.IsNullOrEmpty(def) && wild is not null && wild.TryGetValue(field.Name, out var w))
            def = w;
        return new(
            field.Name,
            string.IsNullOrEmpty(field.Label) ? field.Name : field.Label!,
            ParseKind(field.Kind),
            field.Required,
            def,
            field.Choices);
    }

    private static FieldKind ParseKind(string? kind) => (kind ?? string.Empty).ToLowerInvariant() switch
    {
        "file" => FieldKind.File,
        "bool" or "boolean" or "checkbox" => FieldKind.Bool,
        "choice" or "select" or "enum" => FieldKind.Choice,
        _ => FieldKind.Text,
    };
}
