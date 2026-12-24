from dataclasses import dataclass


@dataclass(frozen=True)
class Tool:
    slug: str
    name: str
    description: str
    button: str
    detail: str
    color: str
    editor: str = ""

    @property
    def local(self):
        return bool(self.editor)

    @property
    def endpoint(self):
        return self.slug.replace("-", "_") + "_tool"

    @property
    def category(self):
        if self.editor:
            return self.editor
        return "image" if self.slug.startswith("image") or self.slug == "compress-image" else "pdf"


TOOLS = [
    Tool("merge-pdf", "Merge PDF", "Combine multiple PDFs into one file.", "Merge PDFs",
         "Choose at least two PDFs. Use the arrows to set the file order before merging.", "#ff9485"),
    Tool("split-pdf", "Split PDF", "Save each PDF page as a separate file.", "Split PDF",
         "Download a ZIP archive with one numbered PDF per page.", "#ffb776"),
    Tool("compress-pdf", "Compress PDF", "Compress by percentage or set a file size limit.", "Compress PDF",
         "Higher compression can soften images. Already optimized PDFs may stay the same size or grow.", "#90c2ff"),
    Tool("pdf-to-word", "PDF to Word", "Turn PDFs into editable Word documents.", "Convert to Word",
         "Convert up to 60 pages, including 10 English scans. Scans use text recognition. Review spelling and layout before sharing.", "#9ab2ff"),
    Tool("image-to-pdf", "Image to PDF", "Make one PDF from your photos or scans.", "Convert to PDF",
         "Add one or more images. Each image becomes a page in the order shown.", "#ffda65"),
    Tool("pdf-to-images", "PDF to Images", "Export PDF pages as JPG or PNG images.", "Convert to images",
         "Get a ZIP of numbered images. Split large PDFs first if the combined image size is too high.", "#80dbbc"),
    Tool("compress-image", "Compress Image", "Shrink JPG, PNG and WebP files by percentage or target size.", "Compress image",
         "Choose a compression level. Higher levels trade image detail for smaller files.", "#bda8ff"),
    Tool("image-to-image", "Convert Image", "Switch between JPG, PNG, WebP and more.", "Convert image",
         "Convert a single image. Animated images use the first frame. Transparent areas turn white in JPG.", "#ffa9c7"),
    Tool("pdf-to-zip", "PDF to ZIP", "Bundle PDF files into one ZIP archive.", "Create ZIP",
         "Keep your PDFs separate in one download. ZIP packaging keeps the original file contents intact.", "#ffc961"),
    Tool("resize-image", "Resize Image", "Change image dimensions in pixels.", "Download image",
         "Set the width or height. Keep proportions on to avoid stretching.", "#89dfcd", editor="image"),
    Tool("rotate-image", "Rotate Image", "Turn a photo left, right or upside down.", "Download image",
         "Rotate in 90° steps. The preview shows how the downloaded image will look.", "#ffa384", editor="image"),
    Tool("watermark-image", "Watermark Image", "Add a name or credit to your photo.", "Download image",
         "Enter a short credit, choose a position and adjust its opacity.", "#c4a8ff", editor="image"),
    Tool("crop-image", "Crop Image", "Trim a photo to a custom frame.", "Download image",
         "Set the left and top edges, then the width and height. The preview shows the area you’ll keep.", "#ffca86", "image"),
    Tool("rotate-pdf", "Rotate PDF", "Turn individual pages or the entire PDF.", "Rotate pages",
         "Choose which pages to turn and a direction. Other pages keep their orientation.", "#97cdfa", "pdf"),
    Tool("remove-pdf-pages", "Remove PDF Pages", "Leave unwanted pages out of a new PDF.", "Remove pages",
         "List the pages to leave out. Keep at least one page.", "#ff9e9e", "pdf"),
    Tool("reorder-pdf", "Reorder PDF", "Rearrange the pages in a document.", "Reorder pages",
         "Enter each page once in the order you want. Ranges can run backwards.", "#92e4bf", "pdf"),
    Tool("extract-pdf-pages", "Extract PDF Pages", "Save selected pages in a single PDF.", "Extract pages",
         "List the pages to keep in the order you want them.", "#ffe17b", "pdf"),
    Tool("watermark-pdf", "Watermark PDF", "Stamp text on selected pages.", "Add watermark",
         "Add a diagonal text mark in the center of the chosen pages.", "#c5adff", "pdf"),
    Tool("image-to-base64", "Image to Base64", "Encode a picture as text or a data URL.", "Encode image",
         "Choose a JPG, PNG or WebP file up to 3 MiB. Base64 is larger than the source image.", "#80dbbc", "image"),
    Tool("base64-to-image", "Base64 to Image", "Turn Base64 text into an image file.", "Decode image",
         "Paste raw Base64 or a data URL for a JPG, PNG or WebP file up to 3 MiB.", "#ffc48c", "image"),
    Tool("color-picker", "Color Picker", "Sample a pixel and copy its HEX or RGB value.", "Pick a color",
         "Select a point on the image or use the arrow keys to move one pixel at a time.", "#ffa9c7", "image"),
    Tool("qr-code-generator", "QR Code Generator", "Make a QR code for a link or text.", "Create QR code",
         "Enter text or a full URL. The code contains your exact input. Scan it before sharing.", "#8fc8ff", "text"),
    Tool("word-counter", "Word Counter", "Count words, characters and lines as you type.", "Count words",
         "Paste your text for live counts. Blank lines count toward the total.", "#ffe17b", "text"),
    Tool("text-case", "Text Case Converter", "Switch to upper, lower, title or sentence case.", "Convert text",
         "Choose a case, then copy or save the converted text.", "#90dfc9", "text"),
    Tool("json-formatter", "JSON Formatter", "Validate, indent or compact JSON.", "Format JSON",
         "Only spacing changes. Numbers, key order and strings stay intact.", "#c6b5ff", "text"),
]
BY_ENDPOINT = {tool.endpoint: tool for tool in TOOLS}
