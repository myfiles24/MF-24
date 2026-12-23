from dataclasses import dataclass


@dataclass(frozen=True)
class Tool:
    slug: str
    name: str
    description: str
    button: str
    detail: str
    color: str
    local: bool = False

    @property
    def endpoint(self):
        return self.slug.replace("-", "_") + "_tool"

    @property
    def category(self):
        return "image" if self.local or self.slug.startswith("image") or self.slug == "compress-image" else "pdf"


TOOLS = [
    Tool("merge-pdf", "Merge PDF", "Combine multiple PDFs into one file.", "Merge PDFs",
         "Choose at least two PDFs. Pages follow the file order shown below.", "#ff9485"),
    Tool("split-pdf", "Split PDF", "Save each PDF page as a separate file.", "Split PDF",
         "Download a ZIP archive with one numbered PDF per page.", "#ffb776"),
    Tool("compress-pdf", "Compress PDF", "Reduce a PDF’s size for sharing.", "Compress PDF",
         "Higher compression can soften images. Already optimized PDFs may stay the same size or grow.", "#90c2ff"),
    Tool("pdf-to-word", "PDF to Word", "Turn PDFs into editable Word documents.", "Convert to Word",
         "Convert up to 60 pages, including 10 English scans. Scans use text recognition. Review spelling and layout before sharing.", "#9ab2ff"),
    Tool("image-to-pdf", "Image to PDF", "Make one PDF from your photos or scans.", "Convert to PDF",
         "Add one or more images. Each image becomes a page in the order shown.", "#ffda65"),
    Tool("pdf-to-images", "PDF to Images", "Export PDF pages as JPG or PNG images.", "Convert to images",
         "Get a ZIP of numbered images. Split large PDFs first if the combined image size is too high.", "#80dbbc"),
    Tool("compress-image", "Compress Image", "Shrink JPG, PNG and WebP files.", "Compress image",
         "Choose a compression level. Higher levels trade image detail for smaller files.", "#bda8ff"),
    Tool("image-to-image", "Convert Image", "Switch between JPG, PNG, WebP and more.", "Convert image",
         "Convert a single image. Animated images use the first frame. Transparent areas turn white in JPG.", "#ffa9c7"),
    Tool("pdf-to-zip", "PDF to ZIP", "Bundle PDF files into one ZIP archive.", "Create ZIP",
         "Keep your PDFs separate in one download. ZIP packaging keeps the original file contents intact.", "#ffc961"),
    Tool("resize-image", "Resize Image", "Change image dimensions in pixels.", "Download image",
         "Set the width or height. Keep proportions on to avoid stretching.", "#89dfcd", local=True),
    Tool("rotate-image", "Rotate Image", "Turn a photo left, right or upside down.", "Download image",
         "Rotate in 90° steps. The preview shows how the downloaded image will look.", "#ffa384", local=True),
    Tool("watermark-image", "Watermark Image", "Add a name or credit to your photo.", "Download image",
         "Enter a short credit, choose a position and adjust its opacity.", "#c4a8ff", local=True),
]
BY_ENDPOINT = {tool.endpoint: tool for tool in TOOLS}
