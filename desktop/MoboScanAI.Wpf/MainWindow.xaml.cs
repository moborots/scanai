using Microsoft.Win32;
using System.Net.Http;
using System.Windows;
using System.Windows.Media.Imaging;

namespace MoboScanAI.Wpf;

public partial class MainWindow : Window
{
    private static readonly HttpClient Http = new() { BaseAddress = new Uri("http://127.0.0.1:8765/") };
    private string? _selectedPath;

    public MainWindow() => InitializeComponent();

    private void AddImage_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFileDialog { Filter = "تصاویر|*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.bmp|همه فایل‌ها|*.*" };
        if (dialog.ShowDialog() != true) return;
        _selectedPath = dialog.FileName;
        SelectedFile.Text = _selectedPath;
        DocumentPreview.Source = new BitmapImage(new Uri(_selectedPath));
        ProcessingStatus.Text = "تصویر بارگذاری شد؛ آماده پیش‌پردازش";
    }

    private async void CheckEngine_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            using var response = await Http.GetAsync("health");
            response.EnsureSuccessStatusCode();
            EngineStatus.Text = "موتور: متصل";
            EngineStatus.Foreground = System.Windows.Media.Brushes.LightGreen;
            ProcessingStatus.Text = "ارتباط با موتور Python برقرار است.";
        }
        catch (Exception ex)
        {
            EngineStatus.Text = "موتور: قطع";
            EngineStatus.Foreground = System.Windows.Media.Brushes.OrangeRed;
            ProcessingStatus.Text = $"موتور در دسترس نیست. ابتدا سرویس Python را اجرا کنید. جزئیات: {ex.Message}";
        }
    }

    private async void Preprocess_Click(object sender, RoutedEventArgs e)
    {
        if (string.IsNullOrWhiteSpace(_selectedPath)) { ProcessingStatus.Text = "ابتدا یک تصویر انتخاب کنید."; return; }
        try
        {
            await using var stream = File.OpenRead(_selectedPath);
            using var form = new MultipartFormDataContent();
            using var file = new StreamContent(stream);
            file.Headers.ContentType = new System.Net.Http.Headers.MediaTypeHeaderValue(
                Path.GetExtension(_selectedPath).ToLowerInvariant() switch { ".png" => "image/png", ".bmp" => "image/bmp", ".tif" or ".tiff" => "image/tiff", _ => "image/jpeg" });
            form.Add(file, "file", Path.GetFileName(_selectedPath));
            using var response = await Http.PostAsync("v1/preprocess", form);
            response.EnsureSuccessStatusCode();
            var bytes = await response.Content.ReadAsByteArrayAsync();
            var outputPath = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyPictures), "MoboScanAI-processed.png");
            await File.WriteAllBytesAsync(outputPath, bytes);
            DocumentPreview.Source = LoadBitmap(outputPath);
            ProcessingStatus.Text = $"پیش‌پردازش انجام شد. خروجی: {outputPath}";
        }
        catch (Exception ex) { ProcessingStatus.Text = $"خطا در پیش‌پردازش: {ex.Message}"; }
    }

    private static BitmapImage LoadBitmap(string path)
    {
        var bitmap = new BitmapImage();
        bitmap.BeginInit(); bitmap.CacheOption = BitmapCacheOption.OnLoad; bitmap.UriSource = new Uri(path); bitmap.EndInit(); bitmap.Freeze();
        return bitmap;
    }

    private void Export_Click(object sender, RoutedEventArgs e) =>
        ProcessingStatus.Text = "API خروجی Excel آماده است؛ اتصال فرم بازبینی و داده‌های OCR در مرحله بعد تکمیل می‌شود.";
}
