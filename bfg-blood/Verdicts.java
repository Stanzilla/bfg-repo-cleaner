import com.madgag.git.bfg.cli.CLIConfig;
import com.madgag.git.bfg.cli.CLIConfig$;
import com.madgag.textmatching.TextReplacementConfig;
import java.io.OutputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.util.List;
import org.eclipse.jgit.lib.ObjectChecker;
import org.eclipse.jgit.lib.ObjectId;

/**
 * Asks a released BFG jar which inputs it accepts, and prints the answers as Blood source.
 *
 * <pre>java -cp path/to/bfg-1.15.0.jar Verdicts.java > verdicts_tests.blood</pre>
 */
public class Verdicts {
    interface Check { void run(List<String> words) throws Exception; }

    static CLIConfig parse(List<String> args) {
        var words = scala.jdk.javaapi.CollectionConverters.asScala(args).toSeq();
        var defaults = CLIConfig$.MODULE$;
        var start = new CLIConfig(defaults.apply$default$1(), defaults.apply$default$2(), defaults.apply$default$3(), defaults.apply$default$4(),
            defaults.apply$default$5(), defaults.apply$default$6(), defaults.apply$default$7(), defaults.apply$default$8(), defaults.apply$default$9(),
            defaults.apply$default$10(), defaults.apply$default$11(), defaults.apply$default$12(), defaults.apply$default$13(),
            defaults.apply$default$14(), defaults.apply$default$15());
        var config = (CLIConfig) defaults.parser().parse(words, start).get();
        if (config.deleteFiles().isDefined()) config.deleteFiles().get().r();
        return config;
    }

    static Check option(String name) { return words -> parse(List.of(name + "=" + String.join("", words))); }

    static byte[] bytes(String before, List<String> words, String after) {
        return (before + String.join("", words) + after).getBytes(StandardCharsets.US_ASCII);
    }

    static String quote(String text) {
        var out = new StringBuilder("\"");
        for (char c : text.toCharArray()) {
            if (c == '$') out.append("$$");
            else if (c == '\\' || c == '"') out.append('\\').append(c);
            else if (c < ' ') out.append(String.format("\\u{%X}", (int) c));
            else out.append(c);
        }
        return out.append('"').toString();
    }

    /** The answers for all lists of at most `longest` words: one bit each, short lists first, 4 bits to a hex digit. */
    static void print(PrintStream out, String name, int longest, List<String> words, Check check) {
        var bits = new StringBuilder();
        int accepted = 0;
        for (int size = 0; size <= longest; size++) {
            for (long n = 0; n < Math.round(Math.pow(words.size(), size)); n++) {
                var input = new String[size];
                long rest = n;
                for (int i = size - 1; i >= 0; i--) {
                    input[i] = words.get((int) (rest % words.size()));
                    rest /= words.size();
                }
                boolean ok = true;
                try { check.run(List.of(input)); } catch (Exception e) { ok = false; }
                bits.append(ok ? '1' : '0');
                if (ok) accepted++;
            }
        }
        int count = bits.length();
        while (bits.length() % 4 != 0) bits.append('0');
        var hex = new StringBuilder();
        for (int i = 0; i < bits.length(); i += 4) hex.append(Character.forDigit(Integer.parseInt(bits.substring(i, i + 4), 2), 16));
        var quoted = new StringBuilder();
        for (String word : words) quoted.append(quoted.length() == 0 ? "" : ", ").append(quote(word));
        out.printf("%n/// The original accepts %d of %d inputs.%npub fn %s() -> Verdicts {%n    Verdicts {%n        words: [%s], inputs: %d,%n        accepted: \"%s\",%n    }%n}%n",
            accepted, count, name, quoted, count, hex);
    }

    public static void main(String[] args) {
        var out = System.out;
        // The option parser of the original reports each refusal.
        System.setErr(new PrintStream(OutputStream.nullOutputStream()));
        System.setOut(new PrintStream(OutputStream.nullOutputStream()));
        var id = "4b825dc642cb6eb9a060e54bf8d69288fbee4904";
        var bad = "g".repeat(40);
        var raw = "i".repeat(20);
        var none = "\0".repeat(20);

        out.println("/// What the original BFG accepts. `Verdicts.java` writes this file.\nnamespace bfg");
        out.println("\npub struct Verdicts {\n    pub words: Vec<str>\n    pub inputs: u64\n    pub accepted: str\n}");
        print(out, "arguments", 3, List.of("repo", "other", "-", "-b", "1K", "-b=1K", "-D=x", "-p", "-B", "3", "--private", "--nope", "-n"), Verdicts::parse);
        print(out, "sizes", 4, List.of("0", "9", "K", "b", "P", "X", "-", "+", ".", " "), option("--strip-blobs-bigger-than"));
        print(out, "numbers", 3, List.of("0", "1", "2147483647", "2147483648", "-", "+", ".", "x", " "), option("--strip-biggest-blobs"));
        print(out, "preferences", 2, List.of("tree", "Tree", "folder", "BLOB", "blob", "file", " ", "s"), option("--fix-filename-duplicates-preferring"));
        print(out, "name_types", 3, List.of("glob:", "literal:", "regex:", "a", "/", "["), option("--delete-files"));
        print(out, "globs", 4, List.of("a", "b", "/", "*", "\\", "[", "]", "{", "}", ",", "-", "!", "^"), option("--delete-files"));
        print(out, "blob_ids", 3, List.of(id, id.substring(0, 24), id.substring(0, 16), "A", "g", " "), words -> ObjectId.fromString(String.join("", words).trim()));
        print(out, "group_references", 4, List.of("$", "0", "1", "2", "{", "}", "x", "\\"),
            words -> TextReplacementConfig.apply("regex:(?<x>a)==>" + String.join("", words), "").apply("a"));
        print(out, "regexes", 3, List.of("a", "0", "1", "(", ")", "(a)", "[", "]", "{", "}", "{1}", "{1,}", "{1,2}", "{2,1}", "{,1}", "*", "+", "?", "|", "\\", "^", "-", ",", "&&"),
            words -> TextReplacementConfig.apply("regex:a" + String.join("", words), "").apply("a"));

        var checker = new ObjectChecker();
        print(out, "trees", 3, List.of(
            "100644 a\0" + raw, "40000 a\0" + raw, "100644 a.b\0" + raw, "40000 b\0" + raw, "100755 c\0" + raw, "120000 d\0" + raw, "160000 e\0" + raw,
            "0100644 f\0" + raw, "110000 f\0" + raw, "100648 f\0" + raw, "100644 f\0" + none, "100644 f\0" + raw.substring(1), "100644 f", "100644",
            "100644 \0" + raw, "100644 a/b\0" + raw, "40000 .\0" + raw, "40000 ..\0" + raw, "40000 .git\0" + raw, "40000 .GIT\0" + raw, "40000 .git.\0" + raw,
            "40000 .git \0" + raw, "40000 .git..\0" + raw, "40000 git~1\0" + raw, "100644 .gitx\0" + raw), words -> checker.checkTree(bytes("", words, "")));
        var people = " A <a> 1 +0000\n";
        print(out, "commits", 5, List.of("tree " + id + "\n", "tree " + id + "0\n", "tree " + bad + "\n", "parent " + id + "\n", "parent " + bad + "\n", "author" + people, "committer" + people, "\n"),
            words -> checker.checkCommit(bytes("", words, "")));
        print(out, "identities", 5, List.of("a", "<", ">", "> ", "1", "1 ", "-", "\n"),
            words -> checker.checkCommit(bytes("tree " + id + "\nauthor ", words, "committer" + people + "\n")));
        print(out, "dates", 5, List.of(" ", "<", ">", "> ", "1", "1 ", "-", "\n"),
            words -> checker.checkCommit(bytes("tree " + id + "\nauthor A <a", words, "committer" + people + "\n")));
        print(out, "tags", 4, List.of("object " + id + "\n", "object x\n", "object " + bad + "\n", "type commit\n", "type x\n", "tag a\n", "tagger" + people, "tagger a\n", "\n"),
            words -> checker.checkTag(bytes("", words, "")));
    }
}
