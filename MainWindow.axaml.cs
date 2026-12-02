using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Platform.Storage;
using Avalonia.Threading;
using RoboOSImager.Providers;

namespace RoboOSImager;

public partial class MainWindow : Window
{
    private readonly ProviderRegistry _providers = ProviderRegistry.CreateDefault();

    public MainWindow()
    {
        InitializeComponent();
        BuildTabs();
    }

    private void Log(string message)
    {
        Dispatcher.UIThread.Post(() =>
        {
            LogBox.Text = (LogBox.Text ?? string.Empty) + message + Environment.NewLine;
            LogBox.CaretIndex = LogBox.Text.Length;
        });
    }

    private void BuildTabs()
    {
        foreach (var provider in _providers.All)
        {
            var panel = new StackPanel { Spacing = 8, Margin = new Thickness(8) };

            foreach (var form in provider.Forms)
            {
                var getters = new Dictionary<string, Func<string?>>();

                panel.Children.Add(new TextBlock
                {
                    Text = form.Label,
                    FontWeight = FontWeight.Bold,
                    Margin = new Thickness(0, 8, 0, 0),
                });

                foreach (var field in form.Fields)
                    getters[field.Name] = AddField(panel, field);

                var run = new Button
                {
                    Content = "Run: " + form.Label,
                    HorizontalAlignment = HorizontalAlignment.Left,
                    Margin = new Thickness(0, 4, 0, 0),
                };
                run.Click += async (_, _) => await RunFormAsync(run, provider, form, getters);
                panel.Children.Add(run);
                panel.Children.Add(new Separator());
            }

            Tabs.Items.Add(new TabItem
            {
                Header = provider.DisplayName,
                Content = new ScrollViewer { Content = panel },
            });
        }
    }

    private Func<string?> AddField(StackPanel panel, FieldSpec field)
    {
        switch (field.Kind)
        {
            case FieldKind.File:
            {
                var text = new TextBox();
                var browse = new Button { Content = "Browse...", Margin = new Thickness(8, 0, 0, 0) };
                browse.Click += async (_, _) =>
                {
                    var path = await PickImageAsync("Select image");
                    if (path is not null)
                        text.Text = path;
                };
                var dock = new DockPanel();
                DockPanel.SetDock(browse, Dock.Right);
                dock.Children.Add(browse);
                dock.Children.Add(text);
                panel.Children.Add(new TextBlock { Text = field.Label });
                panel.Children.Add(dock);
                return () => text.Text;
            }
            case FieldKind.Text:
            {
                var text = new TextBox { Text = field.Default ?? string.Empty };
                panel.Children.Add(new TextBlock { Text = field.Label });
                panel.Children.Add(text);
                return () => text.Text;
            }
            case FieldKind.Bool:
            {
                var check = new CheckBox
                {
                    Content = field.Label,
                    IsChecked = string.Equals(field.Default, "true", StringComparison.OrdinalIgnoreCase),
                };
                panel.Children.Add(check);
                return () => check.IsChecked == true ? "true" : "false";
            }
            case FieldKind.Choice:
            {
                var choices = field.Choices ?? Array.Empty<string>();
                var combo = new ComboBox
                {
                    ItemsSource = choices,
                    SelectedItem = field.Default ?? choices.FirstOrDefault(),
                    Width = 200,
                    HorizontalAlignment = HorizontalAlignment.Left,
                };
                panel.Children.Add(new TextBlock { Text = field.Label });
                panel.Children.Add(combo);
                return () => combo.SelectedItem as string;
            }
            default:
                throw new ArgumentOutOfRangeException(nameof(field), field.Kind, "unknown field kind");
        }
    }

    private async Task RunFormAsync(Button run, IFlashProvider provider, ModeSpec form,
        Dictionary<string, Func<string?>> getters)
    {
        var image = getters.TryGetValue("image", out var imageGetter) ? imageGetter() : null;
        var imageRequired = form.Fields.Any(f => f.Name == "image" && f.Required);
        if (imageRequired && string.IsNullOrWhiteSpace(image))
        {
            Log("error: image required");
            return;
        }

        var options = new Dictionary<string, string>();
        foreach (var field in form.Fields)
        {
            if (field.Name == "image")
                continue;
            if (getters.TryGetValue(field.Name, out var getter))
            {
                var value = getter();
                if (!string.IsNullOrEmpty(value))
                    options[field.Name] = value!;
            }
        }

        run.IsEnabled = false;
        try
        {
            var result = await provider.FlashAsync(new FlashRequest(form.Id, image ?? string.Empty, options), Log);
            Log(result.Sha256 is null ? "done" : $"done, sha256={result.Sha256}");
        }
        catch (Exception ex)
        {
            Log("error: " + ex.Message);
        }
        finally
        {
            run.IsEnabled = true;
        }
    }

    private async Task<string?> PickImageAsync(string title)
    {
        var files = await StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions
        {
            Title = title,
            AllowMultiple = false,
        });
        return files.Count > 0 ? files[0].TryGetLocalPath() : null;
    }
}
