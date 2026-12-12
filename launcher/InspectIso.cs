using System;
using CosmicRecompi;
internal static class InspectIso {
    const string Usage = "Usage: InspectIso.exe <iso-path> [--extract <new-directory>]";

    static int Main(string[] args) {
        if (args.Length == 1 && args[0] == "--help") {
            Console.WriteLine(Usage);
            return 0;
        }

        bool extract = args.Length == 3 && args[1] == "--extract" &&
            !String.IsNullOrWhiteSpace(args[2]);
        if ((args.Length != 1 && !extract) || String.IsNullOrWhiteSpace(args[0]) ||
            args[0].StartsWith("--", StringComparison.Ordinal)) {
            Console.Error.WriteLine(Usage);
            return 2;
        }

        try {
            using (IsoImage image = new IsoImage(args[0])) {
                image.VerifySupportedGame();
                Console.WriteLine("Supported ISO: {0} files, {1} bytes", image.Files.Count, image.TotalBytes);
                if (extract) {
                    DateTime last = DateTime.MinValue;
                    image.ExtractFresh(args[2], System.Threading.CancellationToken.None, delegate(long done, long total, string file) {
                        if ((DateTime.UtcNow - last).TotalSeconds >= 5 || done == total) {
                            last = DateTime.UtcNow; Console.WriteLine("{0}/{1} {2}", done, total, file);
                        }
                    });
                    Console.WriteLine("Extraction completed.");
                }
            }
            return 0;
        } catch (Exception error) { Console.Error.WriteLine(error.Message); return 1; }
    }
}
