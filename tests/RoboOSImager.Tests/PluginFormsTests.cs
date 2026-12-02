using RoboOSImager.Plugins;
using RoboOSImager.Providers;
using Xunit;

namespace RoboOSImager.Tests;

public class PluginFormsTests
{
    [Fact]
    public void BuildsFromManifestForms()
    {
        var manifest = new PluginManifest
        {
            Modes = new[] { "flash" },
            Forms = new List<PluginForm>
            {
                new()
                {
                    Id = "flash",
                    Label = "Flash",
                    Fields = new List<PluginField>
                    {
                        new() { Name = "image", Kind = "file", Required = true },
                        new() { Name = "storage", Kind = "choice", Default = "emmc", Choices = new[] { "emmc", "sd" } },
                    },
                },
            },
        };

        var forms = PluginForms.Build(manifest);

        var form = Assert.Single(forms);
        Assert.Equal("flash", form.Id);
        Assert.Equal("Flash", form.Label);
        Assert.Equal(FieldKind.File, form.Fields[0].Kind);
        Assert.True(form.Fields[0].Required);
        Assert.Equal(FieldKind.Choice, form.Fields[1].Kind);
        Assert.Equal(new[] { "emmc", "sd" }, form.Fields[1].Choices);
    }

    [Fact]
    public void FallsBackToImageFieldPerMode()
    {
        var manifest = new PluginManifest { Modes = new[] { "flash", "erase-qspi" } };

        var forms = PluginForms.Build(manifest);

        Assert.Equal(2, forms.Count);
        Assert.True(forms[0].Fields[0].Required);
        Assert.False(forms[1].Fields[0].Required);
    }
}
