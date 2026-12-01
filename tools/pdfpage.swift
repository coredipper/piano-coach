// Render one PDF page to PNG, to compare an imported song with the printed page.
// Build: swiftc -O tools/pdfpage.swift -o tools/pdfpage   Use: tools/pdfpage FILE.pdf PAGE DPI OUT.png
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

let args = CommandLine.arguments
guard args.count == 5, let pageNumber = Int(args[2]), let dpi = Double(args[3]) else {
    FileHandle.standardError.write("usage: pdfpage FILE.pdf PAGE DPI OUT.png\n".data(using: .utf8)!)
    exit(64)
}
guard let document = CGPDFDocument(URL(fileURLWithPath: args[1]) as CFURL),
      let page = document.page(at: pageNumber) else {
    FileHandle.standardError.write("cannot open page \(pageNumber)\n".data(using: .utf8)!)
    exit(1)
}
let scale = CGFloat(dpi / 72)
let box = page.getBoxRect(.mediaBox)
let width = Int(box.width * scale), height = Int(box.height * scale)
let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                        space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue)!
context.setFillColor(gray: 1, alpha: 1)
context.fill(CGRect(x: 0, y: 0, width: width, height: height))
context.scaleBy(x: scale, y: scale)
context.translateBy(x: -box.minX, y: -box.minY)
context.drawPDFPage(page)
let destination = CGImageDestinationCreateWithURL(URL(fileURLWithPath: args[4]) as CFURL,
                                                  UTType.png.identifier as CFString, 1, nil)!
CGImageDestinationAddImage(destination, context.makeImage()!, nil)
CGImageDestinationFinalize(destination)
print("\(args[4]): \(width)x\(height)")
