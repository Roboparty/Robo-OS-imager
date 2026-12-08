using System.Diagnostics;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Platform.Storage;
using Avalonia.Threading;
using RoboOSImager.Plugins;
using RoboOSImager.Providers;

namespace RoboOSImager;

public partial class MainWindow : Window
{
    private const string PluginsTabHeader = "插件管理";
    private const int FlashTabIndex = 0;
    private const int DevicesTabIndex = 1;

    private ProviderRegistry _providers = ProviderRegistry.CreateDefault();
    private IFlashProvider? _activeProvider;
    private string? _selectedDeviceId;
    private string? _selectedBoard;
    private string? _selectedSoc;
    private string? _activeImage;
    private Action? _rebuildFlash;

    public MainWindow()
    {
        InitializeComponent();
        SideVersion.Text = "v" + AppInfo.Version;
        HeaderVersion.Text = "v" + AppInfo.Version;
        Tabs.SelectionChanged += (_, _) => UpdateSubtitle();
        BuildTabs();
        Tabs.SelectedIndex = 0;
        Nav.SelectedIndex = 0;
        UpdateSubtitle();
    }

    private void UpdateSubtitle()
    {
        HeaderVersion.Text = "v" + AppInfo.Version;
        SubtitleText.Text = Tabs.SelectedIndex switch
        {
            FlashTabIndex => "选择 SoC、目标设备（版型）和镜像，然后开始烧录。",
            DevicesTabIndex => "统一扫描所有已连接的目标。",
            _ => "查看插件状态，或从文件夹 / ZIP 安装新插件。",
        };
    }

    private void OnClearLog(object? sender, Avalonia.Interactivity.RoutedEventArgs e)
        => LogBox.Text = string.Empty;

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
        Nav.Items.Clear();
        Tabs.Items.Clear();

        Nav.Items.Add(BuildNavItemCore("FL", "烧录"));
        Nav.Items.Add(BuildNavItemCore("DV", "设备"));
        Nav.Items.Add(BuildPluginsNavItem());

        Tabs.Items.Add(new TabItem { Header = "烧录", Content = Scroll(BuildFlashTab()) });
        Tabs.Items.Add(new TabItem { Header = "设备", Content = Scroll(BuildDevicesTab()) });
        Tabs.Items.Add(new TabItem { Header = PluginsTabHeader, Content = Scroll(BuildPluginManager()) });

        _rebuildFlash = () =>
        {
            var tab = (TabItem)Tabs.Items[FlashTabIndex]!;
            tab.Content = Scroll(BuildFlashTab());
        };
    }

    private void RebuildAll(bool selectPluginsPage = false)
    {
        _providers = ProviderRegistry.CreateDefault();
        _activeProvider = null;
        _selectedDeviceId = null;
        _selectedBoard = null;
        _selectedSoc = null;
        BuildTabs();
        var target = selectPluginsPage ? Tabs.ItemCount - 1 : FlashTabIndex;
        Tabs.SelectedIndex = target;
        Nav.SelectedIndex = target;
        UpdateSubtitle();
    }

    // ---------- unified flash wizard ----------

    private sealed record FoundDevice(IFlashProvider Provider, string Id, string Name);
    private sealed record SocChoice(IFlashProvider Provider, string? Soc, string? SocName, string Label);

    private Control BuildFlashTab()
    {
        var root = new StackPanel { Spacing = 16 };
        var providers = _providers.All;

        IFlashProvider? selected = _activeProvider is not null && providers.Contains(_activeProvider)
            ? _activeProvider
            : providers.FirstOrDefault(p => p.Class == FlashClass.Board);
        var selectedClass = selected?.Class ?? FlashClass.Board;

        // -- Card 1: 烧录方式 --
        var boardRadio = new RadioButton
        {
            Content = "连着板卡烧录（板子在下载模式）",
            GroupName = "flashClass",
            IsChecked = selectedClass == FlashClass.Board,
        };
        var storageRadio = new RadioButton
        {
            Content = "连着存储烧录（写块设备）",
            GroupName = "flashClass",
            IsChecked = selectedClass == FlashClass.Storage,
            Margin = new Thickness(16, 0, 0, 0),
        };
        var modeRow = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 };
        modeRow.Children.Add(boardRadio);
        modeRow.Children.Add(storageRadio);
        root.Children.Add(Card(Caption("烧录方式", modeRow)));

        // -- Card 2: SoC / 平台 --
        var socItems = new List<SocChoice>();
        var socCombo = new ComboBox { HorizontalAlignment = HorizontalAlignment.Stretch };
        root.Children.Add(Card(Caption("SoC / 平台", socCombo)));

        // -- Card 3: 目标设备（版型） --
        var boardItems = new List<BoardInfo>();
        var boardCombo = new ComboBox { HorizontalAlignment = HorizontalAlignment.Stretch };
        var boardNote = new TextBlock { Classes = { "muted" }, FontSize = 12, IsVisible = false };
        var boardBody = new StackPanel { Spacing = 10 };
        boardBody.Children.Add(new TextBlock { Text = "目标设备", Classes = { "h2" } });
        boardBody.Children.Add(boardCombo);
        boardBody.Children.Add(boardNote);
        var boardCard = Card(boardBody);
        root.Children.Add(boardCard);

        // -- Card 4: 已连接设备 --
        var deviceItems = new List<FoundDevice>();
        var deviceCombo = new ComboBox { IsVisible = false, HorizontalAlignment = HorizontalAlignment.Stretch };
        var deviceStatus = new TextBlock { Text = "未扫描", Classes = { "muted" }, FontSize = 12 };
        var scan = new Button { Content = "扫描设备", Classes = { "primary" }, MinWidth = 120, HorizontalAlignment = HorizontalAlignment.Left };
        var deviceHeader = new Grid { ColumnDefinitions = new ColumnDefinitions("*,Auto") };
        deviceHeader.Children.Add(new TextBlock { Text = "已连接设备", Classes = { "h2" } });
        Grid.SetColumn(deviceStatus, 1);
        deviceHeader.Children.Add(deviceStatus);
        var deviceBody = new StackPanel { Spacing = 10 };
        deviceBody.Children.Add(deviceHeader);
        deviceBody.Children.Add(scan);
        deviceBody.Children.Add(deviceCombo);
        root.Children.Add(Card(deviceBody));

        // -- Card 5: 镜像 --
        var imageBox = new TextBox { Text = _activeImage ?? string.Empty };
        var browse = new Button { Content = "Browse…", Margin = new Thickness(8, 0, 0, 0) };
        browse.Click += async (_, _) =>
        {
            var path = await PickImageAsync("Select image");
            if (path is not null)
            {
                imageBox.Text = path;
                _activeImage = path;
            }
        };
        var imageGrid = new Grid { ColumnDefinitions = new ColumnDefinitions("*,Auto") };
        Grid.SetColumn(browse, 1);
        imageGrid.Children.Add(imageBox);
        imageGrid.Children.Add(browse);
        var imageBody = new StackPanel { Spacing = 10 };
        imageBody.Children.Add(new TextBlock { Text = "镜像", Classes = { "h2" } });
        imageBody.Children.Add(imageGrid);
        var imageCard = Card(imageBody);
        root.Children.Add(imageCard);

        // -- Card 6: 参数 --
        var paramCard = Card(new StackPanel());
        root.Children.Add(paramCard);

        // -- Run --
        var run = new Button { Content = "Run", Classes = { "primary" }, HorizontalAlignment = HorizontalAlignment.Left, MinWidth = 120 };
        root.Children.Add(run);

        var getters = new Dictionary<string, Func<string?>>();
        ModeSpec? currentForm = null;
        var updating = false;

        List<SocChoice> BuildSocChoices()
        {
            var items = new List<SocChoice>();
            foreach (var provider in providers.Where(p => p.Class == selectedClass))
            {
                var groups = provider.Boards
                    .Where(b => !string.IsNullOrWhiteSpace(b.Soc) || !string.IsNullOrWhiteSpace(b.SocName))
                    .Select(b => (b.Soc, b.SocName))
                    .Distinct()
                    .ToList();
                if (groups.Count == 0)
                {
                    var label = string.IsNullOrWhiteSpace(provider.SocName)
                        ? provider.DisplayName
                        : $"{provider.SocName} · {provider.DisplayName}";
                    items.Add(new SocChoice(provider, provider.Soc, provider.SocName, label));
                    continue;
                }
                foreach (var g in groups)
                {
                    var socLabel = string.IsNullOrWhiteSpace(g.SocName)
                        ? (string.IsNullOrWhiteSpace(g.Soc) ? provider.DisplayName : g.Soc!)
                        : g.SocName!;
                    items.Add(new SocChoice(provider, g.Soc, g.SocName, $"{socLabel} · {provider.DisplayName}"));
                }
            }
            return items;
        }

        void RebuildSocCombo()
        {
            updating = true;
            try
            {
                socItems.Clear();
                socItems.AddRange(BuildSocChoices());
                socCombo.ItemsSource = socItems.Select(s => s.Label).ToList();
                var idx = selected is null
                    ? -1
                    : socItems.FindIndex(s => s.Provider == selected && s.Soc == _selectedSoc);
                if (idx < 0 && selected is not null)
                    idx = socItems.FindIndex(s => s.Provider == selected);
                if (idx < 0 && socItems.Count > 0)
                    idx = 0;
                if (idx >= 0)
                {
                    selected = socItems[idx].Provider;
                    _activeProvider = selected;
                    _selectedSoc = socItems[idx].Soc;
                }
                socCombo.SelectedIndex = idx;
            }
            finally
            {
                updating = false;
            }
        }

        List<BoardInfo> BoardsForSelected()
        {
            if (selected is null)
                return new List<BoardInfo>();
            return selected.Boards
                .Where(b => string.IsNullOrEmpty(_selectedSoc) ||
                            string.IsNullOrEmpty(b.Soc) ||
                            b.Soc == _selectedSoc)
                .ToList();
        }

        void RebuildBoardCombo()
        {
            updating = true;
            try
            {
                boardItems.Clear();
                if (selected is null)
                {
                    boardCard.IsVisible = false;
                    return;
                }

                boardItems.AddRange(BoardsForSelected());
                if (boardItems.Count == 0)
                {
                    boardCard.IsVisible = false;
                    return;
                }

                boardCard.IsVisible = true;
                boardCombo.IsVisible = true;
                boardNote.IsVisible = false;
                boardCombo.ItemsSource = boardItems
                    .Select(b => string.IsNullOrWhiteSpace(b.SocName)
                        ? $"{b.Name}  [{b.Id}]"
                        : $"{b.Name}  [{b.Id}] · {b.SocName}")
                    .ToList();
                if (string.IsNullOrEmpty(_selectedBoard) || boardItems.All(b => b.Id != _selectedBoard))
                    _selectedBoard = boardItems[0].Id;
                boardCombo.SelectedIndex = boardItems.FindIndex(b => b.Id == _selectedBoard);
            }
            finally
            {
                updating = false;
            }
        }

        void RebuildParams()
        {
            if (selected is null)
            {
                paramCard.Child = new TextBlock { Text = "没有可用于此方式的平台", Classes = { "muted" } };
                imageCard.IsVisible = false;
                run.IsEnabled = false;
                currentForm = null;
                return;
            }

            currentForm = PrimaryForm(selected);
            imageCard.IsVisible = currentForm.Fields.Any(f => f.Name == "image");
            getters.Clear();
            var panel = new StackPanel { Spacing = 10 };
            panel.Children.Add(new TextBlock { Text = currentForm.Label, Classes = { "h2" } });

            // Per-board defaults (board -> { field: value }); "*" is baked into field.Default.
            var dd = selected.DeviceDefaults;
            string? EffDefault(string name, string? baseDef)
            {
                var key = _selectedBoard ?? _selectedDeviceId;
                if (key is not null && dd is not null &&
                    dd.TryGetValue(key, out var m) && m.TryGetValue(name, out var v))
                    return v;
                return baseDef;
            }

            var deviceField = currentForm.Fields.FirstOrDefault(f => f.Name is "device" or "dev");
            var deviceIsBoard = deviceField is not null &&
                                deviceField.Kind == FieldKind.Choice &&
                                selected.Boards.Count > 0;

            foreach (var field in currentForm.Fields)
            {
                if (field.Name is "image")
                    continue;

                if (field.Name is "device" or "dev")
                {
                    if (deviceIsBoard)
                    {
                        // Board-variant selector: rendered by the 目标设备 card.
                        if (string.IsNullOrEmpty(_selectedBoard) && field.Choices is { Count: > 0 })
                            _selectedBoard = !string.IsNullOrEmpty(field.Default) && field.Choices.Contains(field.Default)
                                ? field.Default : field.Choices[0];
                        continue;
                    }

                    // Port / block device: render as a normal text field.
                    var effectiveDevice = field with { Default = EffDefault(field.Name, field.Default) };
                    getters[field.Name] = AddField(panel, effectiveDevice);
                    continue;
                }

                var effective = field with { Default = EffDefault(field.Name, field.Default) };
                getters[field.Name] = AddField(panel, effective);
            }
            paramCard.Child = panel;
            run.IsEnabled = true;
        }

        boardRadio.IsCheckedChanged += (_, _) => { if (boardRadio.IsChecked == true) SetClass(FlashClass.Board); };
        storageRadio.IsCheckedChanged += (_, _) => { if (storageRadio.IsChecked == true) SetClass(FlashClass.Storage); };

        void SetClass(FlashClass c)
        {
            if (selectedClass == c)
                return;
            selectedClass = c;
            selected = null;
            _activeProvider = null;
            _selectedSoc = null;
            _selectedBoard = null;
            deviceItems.Clear();
            deviceCombo.ItemsSource = null;
            deviceCombo.IsVisible = false;
            deviceStatus.Text = "未扫描";
            RebuildSocCombo();
            RebuildBoardCombo();
            RebuildParams();
        }

        socCombo.SelectionChanged += (_, _) =>
        {
            if (updating)
                return;
            var idx = socCombo.SelectedIndex;
            if (idx < 0 || idx >= socItems.Count)
                return;
            var item = socItems[idx];
            if (selected != item.Provider || _selectedSoc != item.Soc)
            {
                selected = item.Provider;
                _activeProvider = item.Provider;
                _selectedSoc = item.Soc;
                _selectedBoard = null;
            }
            RebuildBoardCombo();
            RebuildParams();
            Log($"SoC: {item.Label}");
        };

        boardCombo.SelectionChanged += (_, _) =>
        {
            if (updating)
                return;
            var idx = boardCombo.SelectedIndex;
            if (idx < 0 || idx >= boardItems.Count)
                return;
            _selectedBoard = boardItems[idx].Id;
            RebuildParams();
            Log($"目标设备: {boardItems[idx].Name} ({_selectedBoard})");
        };

        scan.Click += async (_, _) =>
        {
            scan.IsEnabled = false;
            deviceStatus.Text = "扫描中…";
            try
            {
                var targets = providers.Where(p => p.Class == selectedClass).ToList();
                var found = await ScanAsync(targets, Log);
                deviceItems.Clear();
                deviceItems.AddRange(found);
                deviceCombo.ItemsSource = found
                    .Select(d => $"{d.Provider.DisplayName} · {d.Name}  [{d.Id}]")
                    .ToList();
                deviceCombo.IsVisible = found.Count > 0;
                deviceCombo.SelectedIndex = found.Count > 0 ? 0 : -1;
                deviceStatus.Text = found.Count == 0 ? "未发现设备" : $"发现 {found.Count} 个设备";
                if (found.Count == 0)
                    Log("未发现设备：确认已进下载模式 / 已插卡，并检查驱动。");
            }
            catch (Exception ex)
            {
                deviceStatus.Text = "扫描失败";
                Log("error: " + ex.Message);
            }
            finally
            {
                scan.IsEnabled = true;
            }
        };

        deviceCombo.SelectionChanged += (_, _) =>
        {
            var idx = deviceCombo.SelectedIndex;
            if (idx < 0 || idx >= deviceItems.Count)
                return;
            var found = deviceItems[idx];
            _selectedDeviceId = found.Id;
            if (found.Provider != selected)
            {
                selected = found.Provider;
                _activeProvider = found.Provider;
                if (found.Provider.Class != selectedClass)
                {
                    selectedClass = found.Provider.Class;
                    boardRadio.IsChecked = selectedClass == FlashClass.Board;
                    storageRadio.IsChecked = selectedClass == FlashClass.Storage;
                    _selectedSoc = null;
                    _selectedBoard = null;
                    RebuildSocCombo();
                }
                else
                {
                    _selectedSoc = null;
                    _selectedBoard = null;
                    RebuildSocCombo();
                }
                RebuildBoardCombo();
                RebuildParams();
            }
            Log($"选中 {found.Provider.DisplayName}: {found.Name} ({found.Id})");
        };

        run.Click += async (_, _) => await RunWizardAsync(run, selected, currentForm, getters, imageBox.Text);

        RebuildSocCombo();
        RebuildBoardCombo();
        RebuildParams();
        return root;
    }

    private async Task RunWizardAsync(Button run, IFlashProvider? provider, ModeSpec? form,
        Dictionary<string, Func<string?>> getters, string image)
    {
        if (provider is null || form is null)
        {
            Log("error: 请先选择目标平台");
            return;
        }

        var hasImage = form.Fields.Any(f => f.Name == "image");
        var imageRequired = form.Fields.Any(f => f.Name == "image" && f.Required);
        if (hasImage)
            _activeImage = image;
        if (imageRequired && string.IsNullOrWhiteSpace(image))
        {
            Log("error: image required");
            return;
        }

        var options = new Dictionary<string, string>();
        foreach (var field in form.Fields)
        {
            if (field.Name is "image" or "device" or "dev")
                continue;
            if (getters.TryGetValue(field.Name, out var getter))
            {
                var value = getter();
                if (!string.IsNullOrEmpty(value))
                    options[field.Name] = value!;
            }
        }

        // 目标设备 (board variant) is a distinct axis from the runtime port.
        if (!string.IsNullOrEmpty(_selectedBoard))
            options["board"] = _selectedBoard!;

        var deviceField = form.Fields.FirstOrDefault(f => f.Name is "device" or "dev");
        if (deviceField is not null)
        {
            var deviceIsBoard = deviceField.Kind == FieldKind.Choice && provider.Boards.Count > 0;
            if (deviceIsBoard)
            {
                if (!string.IsNullOrEmpty(_selectedBoard))
                    options[deviceField.Name] = _selectedBoard!;
            }
            else
            {
                string? value = getters.TryGetValue(deviceField.Name, out var getter) ? getter() : null;
                if (string.IsNullOrEmpty(value))
                    value = _selectedDeviceId;
                if (!string.IsNullOrEmpty(value))
                    options[deviceField.Name] = value!;
            }
        }

        run.IsEnabled = false;
        try
        {
            var result = await provider.FlashAsync(
                new FlashRequest(form.Id, image, options), Log);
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

    // ---------- unified device scan ----------

    private Control BuildDevicesTab()
    {
        var root = new StackPanel { Spacing = 16 };
        var results = new List<FoundDevice>();

        var status = new TextBlock { Text = "未扫描", Classes = { "muted" }, FontSize = 12 };
        var scanAll = new Button { Content = "扫描全部设备", Classes = { "primary" }, MinWidth = 140, HorizontalAlignment = HorizontalAlignment.Left };

        var header = new Grid { ColumnDefinitions = new ColumnDefinitions("*,Auto") };
        header.Children.Add(new TextBlock { Text = "设备", Classes = { "h2" } });
        Grid.SetColumn(status, 1);
        header.Children.Add(status);

        var list = new ListBox { MinHeight = 160 };

        var go = new Button
        {
            Content = "在烧录中使用此设备 →",
            Classes = { "primary" },
            IsEnabled = false,
            HorizontalAlignment = HorizontalAlignment.Left,
        };

        list.SelectionChanged += (_, _) => go.IsEnabled = list.SelectedIndex >= 0 && list.SelectedIndex < results.Count;

        go.Click += (_, _) =>
        {
            var idx = list.SelectedIndex;
            if (idx < 0 || idx >= results.Count)
                return;
            var d = results[idx];
            _activeProvider = d.Provider;
            _selectedDeviceId = d.Id;
            Tabs.SelectedIndex = FlashTabIndex;
            Nav.SelectedIndex = FlashTabIndex;
            _rebuildFlash?.Invoke();
            UpdateSubtitle();
            Log($"在烧录中使用 {d.Provider.DisplayName}: {d.Name} ({d.Id})");
        };

        var body = new StackPanel { Spacing = 10 };
        body.Children.Add(header);
        body.Children.Add(scanAll);
        body.Children.Add(list);
        body.Children.Add(go);
        root.Children.Add(Card(body));

        scanAll.Click += async (_, _) =>
        {
            scanAll.IsEnabled = false;
            status.Text = "扫描中…";
            try
            {
                results.Clear();
                results.AddRange(await ScanAsync(_providers.All, Log));
                list.ItemsSource = results
                    .Select(d => $"{ClassLabel(d.Provider.Class)}  {d.Provider.DisplayName} · {d.Name}  [{d.Id}]")
                    .ToList();
                list.SelectedIndex = -1;
                go.IsEnabled = false;
                status.Text = results.Count == 0 ? "未发现设备" : $"发现 {results.Count} 个设备";
            }
            catch (Exception ex)
            {
                status.Text = "扫描失败";
                Log("error: " + ex.Message);
            }
            finally
            {
                scanAll.IsEnabled = true;
            }
        };

        return root;
    }

    private static string ClassLabel(FlashClass c) => c == FlashClass.Storage ? "[存储]" : "[板卡]";

    private static async Task<List<FoundDevice>> ScanAsync(
        IReadOnlyList<IFlashProvider> providers, Action<string> log)
    {
        var found = new List<FoundDevice>();
        foreach (var provider in providers)
        {
            try
            {
                var devices = await DetectWithTimeout(provider, log, TimeSpan.FromSeconds(20));
                found.AddRange(devices.Select(d => new FoundDevice(provider, d.Id, d.Name)));
            }
            catch (Exception ex)
            {
                log($"scan {provider.Id}: {ex.Message}");
            }
        }
        return found;
    }

    private static async Task<IReadOnlyList<DeviceInfo>> DetectWithTimeout(
        IFlashProvider provider, Action<string> log, TimeSpan timeout)
    {
        using var cts = new CancellationTokenSource(timeout);
        try
        {
            return await provider.DetectAsync(new Dictionary<string, string>(), log, cts.Token)
                .ConfigureAwait(false);
        }
        catch (OperationCanceledException)
        {
            return Array.Empty<DeviceInfo>();
        }
    }

    private static ModeSpec PrimaryForm(IFlashProvider provider)
    {
        var forms = provider.Forms;
        if (forms.Count == 0)
            return new ModeSpec("default", "Flash", Array.Empty<FieldSpec>());
        return forms.FirstOrDefault(f =>
                   f.Id.Equals("flash", StringComparison.OrdinalIgnoreCase) ||
                   f.Id.Equals("write", StringComparison.OrdinalIgnoreCase))
               ?? forms[0];
    }

    // ---------- field rendering ----------

    private Func<string?> AddField(StackPanel panel, FieldSpec field, Action? onChange = null)
    {
        switch (field.Kind)
        {
            case FieldKind.File:
            {
                var text = new TextBox();
                var browse = new Button { Content = "Browse…", Margin = new Thickness(8, 0, 0, 0) };
                browse.Click += async (_, _) =>
                {
                    var path = await PickImageAsync("Select file");
                    if (path is not null)
                        text.Text = path;
                };
                var grid = new Grid { ColumnDefinitions = new ColumnDefinitions("*,Auto") };
                Grid.SetColumn(browse, 1);
                grid.Children.Add(text);
                grid.Children.Add(browse);
                panel.Children.Add(Label(field.Label));
                panel.Children.Add(grid);
                return () => text.Text;
            }
            case FieldKind.Text:
            {
                var text = new TextBox { Text = field.Default ?? string.Empty };
                panel.Children.Add(Label(field.Label));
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
                    Width = 220,
                    HorizontalAlignment = HorizontalAlignment.Left,
                };
                if (onChange is not null)
                    combo.SelectionChanged += (_, _) => onChange();
                panel.Children.Add(Label(field.Label));
                panel.Children.Add(combo);
                return () => combo.SelectedItem as string;
            }
            default:
                throw new ArgumentOutOfRangeException(nameof(field), field.Kind, "unknown field kind");
        }
    }

    // ---------- plugin manager ----------

    private Control BuildPluginManager()
    {
        var root = new StackPanel { Spacing = 16 };
        root.Children.Add(BuildPluginRootCard());

        var plugins = PluginCatalog.Scan();
        if (plugins.Count == 0)
            root.Children.Add(BuildEmptyPluginsCard());

        foreach (var plugin in plugins)
            root.Children.Add(BuildPluginCard(plugin));

        return root;
    }

    private Border BuildPluginRootCard()
    {
        var body = new StackPanel { Spacing = 10 };
        body.Children.Add(new TextBlock { Text = "插件目录", Classes = { "h2" } });
        body.Children.Add(new TextBlock
        {
            Text = PluginCatalog.Root,
            Classes = { "muted" },
            FontFamily = new FontFamily("Cascadia Mono, Consolas, monospace"),
            FontSize = 12,
            TextWrapping = TextWrapping.Wrap,
        });

        var buttons = new WrapPanel { Orientation = Orientation.Horizontal };
        var refresh = new Button { Content = "刷新", Margin = new Thickness(0, 0, 8, 8) };
        refresh.Click += (_, _) => RebuildAll(selectPluginsPage: true);
        var open = new Button { Content = "打开目录", Margin = new Thickness(0, 0, 8, 8) };
        open.Click += (_, _) => OpenInExplorer(PluginCatalog.Root);
        var installFolder = new Button { Content = "从文件夹安装", Margin = new Thickness(0, 0, 8, 8) };
        installFolder.Click += async (_, _) => await InstallFromFolderAsync();
        var installZip = new Button
        {
            Content = "从 ZIP 安装",
            Classes = { "primary" },
            Margin = new Thickness(0, 0, 8, 8),
        };
        installZip.Click += async (_, _) => await InstallFromZipAsync();

        buttons.Children.Add(refresh);
        buttons.Children.Add(open);
        buttons.Children.Add(installFolder);
        buttons.Children.Add(installZip);
        body.Children.Add(buttons);

        return Card(body);
    }

    private static Border BuildEmptyPluginsCard()
    {
        var body = new StackPanel { Spacing = 8 };
        body.Children.Add(new TextBlock { Text = "还没有发现插件", Classes = { "h2" } });
        body.Children.Add(new TextBlock
        {
            Text = "把插件文件夹放到上面的目录，或用「从文件夹安装 / 从 ZIP 安装」。"
                   + "也可以用环境变量 ROBOOSIMAGER_PLUGINS 指向其他目录。",
            Classes = { "secondary" },
            TextWrapping = TextWrapping.Wrap,
        });
        return Card(body);
    }

    private Border BuildPluginCard(InstalledPlugin plugin)
    {
        var body = new StackPanel { Spacing = 8 };

        var header = new Grid { ColumnDefinitions = new ColumnDefinitions("Auto,*,Auto") };
        var icon = TryBuildIcon(plugin.IconPath, 40, 9, new Thickness(0, 0, 12, 0));
        if (icon is not null)
            header.Children.Add(icon);

        var title = new TextBlock
        {
            Text = plugin.Name,
            Classes = { "h2" },
            TextTrimming = TextTrimming.CharacterEllipsis,
            VerticalAlignment = VerticalAlignment.Center,
        };
        Grid.SetColumn(title, 1);
        header.Children.Add(title);

        var pill = BuildStatusPill(plugin.Status);
        Grid.SetColumn(pill, 2);
        header.Children.Add(pill);
        body.Children.Add(header);

        var meta = new List<string> { $"id: {plugin.Id}" };
        if (!string.IsNullOrWhiteSpace(plugin.ToolName))
            meta.Add($"tool: {plugin.ToolName}");
        meta.Add("v" + (string.IsNullOrWhiteSpace(plugin.Version) ? "?" : plugin.Version));
        if (plugin.ApiVersion > 0)
            meta.Add($"api {plugin.ApiVersion}");
        if (plugin.Kind != "-")
            meta.Add(plugin.Kind);
        meta.Add(plugin.Platforms.Count == 0 ? "all platforms" : string.Join(", ", plugin.Platforms));
        body.Children.Add(new TextBlock
        {
            Text = string.Join("   ·   ", meta),
            Classes = { "secondary" },
            FontSize = 12,
            TextWrapping = TextWrapping.Wrap,
        });

        if (plugin.Modes.Count > 0)
            body.Children.Add(new TextBlock
            {
                Text = "modes: " + string.Join(", ", plugin.Modes),
                Classes = { "muted" },
                FontSize = 12,
                TextWrapping = TextWrapping.Wrap,
            });

        if (plugin.Status == PluginStatus.Invalid && plugin.Error is not null)
            body.Children.Add(new TextBlock
            {
                Text = plugin.Error,
                Foreground = new SolidColorBrush(Color.Parse("#FF99A4")),
                FontSize = 12,
                TextWrapping = TextWrapping.Wrap,
            });

        body.Children.Add(Label(plugin.Directory));

        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Margin = new Thickness(0, 4, 0, 0) };
        var open = new Button { Content = "打开位置" };
        open.Click += (_, _) => OpenInExplorer(plugin.Directory);
        buttons.Children.Add(open);

        var uninstall = new Button { Content = "卸载", Classes = { "danger" } };
        var confirming = false;
        uninstall.Click += (_, _) =>
        {
            if (!confirming)
            {
                confirming = true;
                uninstall.Content = "确认卸载?";
                return;
            }

            if (TryUninstall(plugin))
                RebuildAll(selectPluginsPage: true);
        };
        buttons.Children.Add(uninstall);
        body.Children.Add(buttons);

        return Card(body);
    }

    private static Border BuildStatusPill(PluginStatus status)
    {
        var (text, color) = status switch
        {
            PluginStatus.Loaded => ("已加载", "#6CCB5F"),
            PluginStatus.Untested => ("未验证平台", "#FFB900"),
            _ => ("无效", "#FF99A4"),
        };

        return new Border
        {
            Background = new SolidColorBrush(Color.Parse("#1F" + color[1..])),
            BorderBrush = new SolidColorBrush(Color.Parse(color)),
            BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(4),
            Padding = new Thickness(8, 3),
            VerticalAlignment = VerticalAlignment.Center,
            Child = new TextBlock
            {
                Text = text,
                FontSize = 11,
                Foreground = new SolidColorBrush(Color.Parse(color)),
            },
        };
    }

    private bool TryUninstall(InstalledPlugin plugin)
    {
        try
        {
            PluginInstaller.Uninstall(plugin);
            Log($"removed plugin {plugin.Id}: {plugin.Directory}");
            return true;
        }
        catch (Exception ex)
        {
            Log("error: 卸载失败 - " + ex.Message);
            return false;
        }
    }

    private async Task InstallFromFolderAsync()
    {
        var folders = await StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions
        {
            Title = "选择插件文件夹（包含 manifest.json）",
            AllowMultiple = false,
        });
        var source = folders.Count > 0 ? folders[0].TryGetLocalPath() : null;
        if (source is not null)
            InstallFromDirectory(source);
    }

    private async Task InstallFromZipAsync()
    {
        var files = await StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions
        {
            Title = "选择插件 ZIP",
            AllowMultiple = false,
            FileTypeFilter = new[]
            {
                new FilePickerFileType("ZIP archive") { Patterns = new[] { "*.zip" } },
            },
        });
        var zip = files.Count > 0 ? files[0].TryGetLocalPath() : null;
        if (zip is null)
            return;

        try
        {
            var destination = PluginInstaller.InstallFromZip(zip);
            Log($"installed plugin -> {destination}");
            RebuildAll(selectPluginsPage: true);
        }
        catch (Exception ex)
        {
            Log("error: 安装失败 - " + ex.Message);
        }
    }

    private void InstallFromDirectory(string source)
    {
        try
        {
            var destination = PluginInstaller.Install(source);
            Log($"installed plugin -> {destination}");
            RebuildAll(selectPluginsPage: true);
        }
        catch (Exception ex)
        {
            Log("error: 安装失败 - " + ex.Message);
        }
    }

    private void OpenInExplorer(string path)
    {
        try
        {
            Directory.CreateDirectory(path);
            var start = new ProcessStartInfo
            {
                FileName = path,
                UseShellExecute = true,
            };
            Process.Start(start);
        }
        catch (Exception ex)
        {
            Log("error: 打开目录失败 - " + ex.Message);
        }
    }

    // ---------- shared helpers ----------

    private static Control Scroll(Control content) =>
        new ScrollViewer { Padding = new Thickness(0, 0, 10, 0), Content = content };

    private static Control Caption(string title, Control child)
    {
        var body = new StackPanel { Spacing = 10 };
        body.Children.Add(new TextBlock { Text = title, Classes = { "h2" } });
        body.Children.Add(child);
        return body;
    }

    private static Control? TryBuildIcon(string? path, int size, int radius, Thickness margin = default)
    {
        if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
            return null;

        try
        {
            return new Border
            {
                Width = size,
                Height = size,
                CornerRadius = new CornerRadius(radius),
                ClipToBounds = true,
                Margin = margin,
                Child = new Image
                {
                    Source = new Bitmap(path),
                    Stretch = Stretch.UniformToFill,
                },
            };
        }
        catch
        {
            return null;
        }
    }

    private static TextBlock Label(string text)
        => new() { Text = text, Classes = { "label" } };

    private static Border Card(Control child)
    {
        var card = new Border { Child = child };
        card.Classes.Add("panel");
        return card;
    }

    private static ListBoxItem BuildPluginsNavItem()
        => BuildNavItemCore("PL", PluginsTabHeader);

    private static ListBoxItem BuildNavItemCore(string badgeText, string label)
    {
        var badge = BuildBadge(badgeText);

        return new ListBoxItem
        {
            Content = new StackPanel
            {
                Orientation = Orientation.Horizontal,
                Spacing = 12,
                Children =
                {
                    badge,
                    new TextBlock
                    {
                        Text = label,
                        MaxWidth = 146,
                        VerticalAlignment = VerticalAlignment.Center,
                        TextTrimming = TextTrimming.CharacterEllipsis,
                    },
                },
            },
        };
    }

    private static Control BuildBadge(string text) =>
        new Border
        {
            Width = 26,
            Height = 26,
            CornerRadius = new CornerRadius(7),
            Background = new SolidColorBrush(Color.Parse("#2460CDFF")),
            Child = new TextBlock
            {
                Text = text,
                FontSize = 10,
                FontWeight = FontWeight.SemiBold,
                Foreground = new SolidColorBrush(Color.Parse("#60CDFF")),
                HorizontalAlignment = HorizontalAlignment.Center,
                VerticalAlignment = VerticalAlignment.Center,
            },
        };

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
