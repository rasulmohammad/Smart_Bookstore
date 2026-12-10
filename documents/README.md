# Assistant documents

The chat assistant answers from the files in this folder. Each subfolder sets who may see
its files:

| Folder | Seen by |
|---|---|
| `public/` | everyone, including visitors |
| `customer/` | registered customers, VIPs and the Super-User |
| `vip/` | VIPs and the Super-User |
| `admin/` | the Super-User only |

Write plain Markdown or `.txt`. Start each file with a `# Title` line. Keep paragraphs short
and on one topic each, and give each topic its own `## Heading`: the assistant retrieves one
section at a time, not whole files. Files outside these four folders, like this README, are
not indexed.

The index updates on the next question after you add, change or delete a file. Only files
that changed are embedded again.
