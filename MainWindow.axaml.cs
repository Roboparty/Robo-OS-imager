using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Platform.Storage;
using Avalonia.Threading;
using RoboOSImager.Services;

namespace RoboOSImager;

public partial class MainWindow : Window
{
    public MainWindow()
    {
        InitializeComponent();
        this.FindControl<TextBox>("DevicePath")!.Watermark =
            OperatingSystem.IsWindows() ? @"\\.\PhysicalDrive2" : "/dev/sdX";
    }

    private void Log(string message)
    {
        Dispatcher.UIThread.Post(() =>
        {
            LogBox.Text = (LogBox.Text ?? string.Empty) + message + Environment.NewLine;
            LogBox.CaretIndex = LogBox.Text.Length;
        });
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

    private async void OnBrowseRkImage(object? sender, RoutedEventArgs e)
    {
        var path = await PickImageAsync("Select raw image (.img)");
        if (path is not null)
            this.FindControl<TextBox>("RkImagePath")!.Text = path;
    }

    private async void OnBrowseWriteImage(object? sender, RoutedEventArgs e)
    {
        var path = await PickImageAsync("Select image");
        if (path is not null)
            this.FindControl<TextBox>("WriteImagePath")!.Text = path;
    }

    private async void OnFlash(object? sender, RoutedEventArgs e)
    {
        var image = this.FindControl<TextBox>("RkImagePath")!.Text;
        if (string.IsNullOrWhiteSpace(image))
        {
            Log("error: select an image first");
            return;
        }

        var loader = Paths.FindLoader();
        if (loader is null)
        {
            Log("error: built-in MiniLoaderAll.bin not found");
            return;
        }

        var storage = this.FindControl<ComboBox>("StorageCombo")!.SelectedIndex == 1 ? "sd" : "emmc";
        SetBusy(true, "FlashButton");
        try
        {
            var svc = new RkFlashService();
            await svc.FlashAsync(loader, image, storage, Log);
            Log("done: miniloader + image written");
        }
        catch (Exception ex)
        {
            Log("error: " + ex.Message);
        }
        finally
        {
            SetBusy(false, "FlashButton");
        }
    }

    private async void OnEraseQspi(object? sender, RoutedEventArgs e)
    {
        if (this.FindControl<CheckBox>("ConfirmErase")!.IsChecked != true)
        {
            Log("error: tick the confirmation to erase QSPI");
            return;
        }

        var loader = Paths.FindLoader();
        if (loader is null)
        {
            Log("error: built-in MiniLoaderAll.bin not found");
            return;
        }

        SetBusy(true, "EraseButton");
        try
        {
            var svc = new RkFlashService();
            await svc.EraseQspiAsync(loader, Log);
            Log("done: QSPI flash erased");
        }
        catch (Exception ex)
        {
            Log("error: " + ex.Message);
        }
        finally
        {
            SetBusy(false, "EraseButton");
        }
    }

    private async void OnWrite(object? sender, RoutedEventArgs e)
    {
        var image = this.FindControl<TextBox>("WriteImagePath")!.Text;
        var device = this.FindControl<TextBox>("DevicePath")!.Text;
        if (string.IsNullOrWhiteSpace(image) || string.IsNullOrWhiteSpace(device))
        {
            Log("error: select an image and a target device");
            return;
        }

        var verify = this.FindControl<CheckBox>("VerifyCheck")!.IsChecked == true;
        SetBusy(true, "WriteButton");
        try
        {
            await DiskImageWriter.WriteAsync(image, device, verify, Log);
            Log("done");
        }
        catch (Exception ex)
        {
            Log("error: " + ex.Message);
        }
        finally
        {
            SetBusy(false, "WriteButton");
        }
    }

    private void SetBusy(bool busy, string buttonName)
    {
        this.FindControl<Button>(buttonName)!.IsEnabled = !busy;
    }
}
