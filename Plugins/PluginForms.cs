using RoboOSImager.Providers;

namespace RoboOSImager.Plugins;

internal static class PluginForms
{
    public static IReadOnlyList<ModeSpec> Build(PluginManifest manifest)
    {
        if (manifest.Forms is { Count: > 0 })
        {
            return manifest.Forms.Select(form => new ModeSpec(
                string.IsNullOrEmpty(form.Id) ? "default" : form.Id,
                form.Label ?? form.Id,
                (form.Fields ?? new List<PluginField>()).Select(ToFieldSpec).ToList()))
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

    private static FieldSpec ToFieldSpec(PluginField field) => new(
        field.Name,
        string.IsNullOrEmpty(field.Label) ? field.Name : field.Label!,
        ParseKind(field.Kind),
        field.Required,
        field.Default,
        field.Choices);

    private static FieldKind ParseKind(string? kind) => (kind ?? string.Empty).ToLowerInvariant() switch
    {
        "file" => FieldKind.File,
        "bool" or "boolean" or "checkbox" => FieldKind.Bool,
        "choice" or "select" or "enum" => FieldKind.Choice,
        _ => FieldKind.Text,
    };
}
