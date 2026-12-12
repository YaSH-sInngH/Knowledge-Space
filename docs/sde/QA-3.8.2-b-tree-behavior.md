<a id="topic-3-8-2"></a>
# 3.8.2 B-tree behavior

The document lookup that once searched one small index page now serves 30,000 records. Nobody rebuilt the application, yet the index acquired a root above several dozen leaf pages. Why does a lookup still work, and why can adding an index make writes more expensive even when reads become cheaper?

[3.3.1](QA-3.3.1-b-tree-indexes.md#topic-3-3-1) introduced choosing B-tree access for application queries. Here we investigate the physical structure behind that choice, continuing the document-storage scenario from [3.8.1](QA-3.8.1-pages-and-storage-layout.md#topic-3-8-1).

## 3.8.2.1 Use a small directory to avoid inspecting every page

The heap does not maintain document-ID order. A lookup without a useful access path may have to inspect many heap pages. A B-tree index stores ordered keys and references leading toward matching table row versions.

Its root is the entry point. Internal pages contain separator information that directs a search toward a narrower key range. Leaf pages contain the index entries for that range. A balanced tree keeps leaf depth uniform; it does not mean every page has the same number of entries or that values are evenly distributed.

```text
                 root separators
                  |                 |
          smaller key range   larger key range
                  |                 |
             leaf entries -> leaf entries
                  |                 |
              heap tuples       heap tuples
```

This schematic omits intermediate levels and concurrency machinery. The horizontal arrow represents ordered leaf traversal, not physical adjacency of the files' blocks. PostgreSQL B-tree pages maintain sibling links and boundary information that help searches navigate during structural changes.

A page holds many keys, so each internal step can select among many children. This branching capacity is called fanout. Shorter index entries generally leave room for more entries per page; wide keys and included payload can increase page count and reduce fanout. A shallow index can therefore still represent a large table, though heap visibility checks and fetched payload remain additional work.

## 3.8.2.2 Walk a lookup and then a range

Our key is `(tenant_id,doc_id)`, ordered lexicographically: compare tenant first, then document within the same tenant. For tenant 1/document 29,998, root separators guide the search to a leaf containing the relevant ordered interval.

The requested report is not a single equality lookup. It asks for document IDs at least 29,998 in ascending order. Once the search reaches the range's beginning, the scan can continue through later leaf entries, following sibling links if needed. Three records in this fixture qualify: 29,998, 29,999, and 30,000.

The mechanism explains both the advantage and its limit. Locating a range can take a small number of tree levels, but returning a million matching entries still requires processing a million matches and possibly many heap pages. “Logarithmic lookup” does not mean every indexed query has logarithmic total work regardless of output size.

The planner may choose a different path for a broad range. An index existing does not force its use, and a sequential scan is not evidence the index is broken. The fraction of matching rows, heap locality, selected columns, ordering, and estimated costs affect the choice.

## 3.8.2.3 Let a full page split while preserving searchability

Inserting another entry into a leaf with insufficient space can require a page split: some entries move to another page, and parent-level information must describe the new range. If a parent also needs space, changes can propagate upward. A root split introduces another level.

The diagnostic query reads two control fields rather than guessing the tree's height from its byte size:

```sql
SELECT root,level FROM bt_metap('storage_tree.lookup');
```

`root` is the root block number, and `level` counts its distance above leaves, whose level is zero. The Python reference keeps the result in `small`, performs the inserts, and stores a second observation in `large`. Comparing their level fields tests the structural change without requiring a particular future root block number.

Our one-row index initially has root block 1 at level 0, meaning the root itself is a leaf. After inserting the remaining documents, inspection reports root block 3 at level 1 and 82 leaf pages. These are measured layout values for PostgreSQL 18.1, not stable block numbers applications should retain.

Splits cost writes and may increase the structure's footprint. PostgreSQL provides fillfactor settings controlling how full index pages are initially packed during index creation/rebuild and affecting some later split behavior. Reserved space can accommodate future inserts at the cost of a larger initial index. It does not guarantee no future split.

Insertion order matters too. Increasing keys concentrate activity near one end of the tree, while random keys target a wider set of pages. Under concurrency, that changes cache locality and contention. Neither order is universally free or universally disastrous; this serial fixture does not measure the trade-off.

A primary-key index is still separate from PostgreSQL's ordinary heap. Defining a primary key does not make the table permanently physically sorted by that key. An index order and heap layout can become more or less correlated as writes occur.

## 3.8.2.4 Compress repeated keys without losing row references

Many document rows share tenant 1. An index on tenant alone therefore contains many equal keys. PostgreSQL B-tree deduplication can represent eligible equal-key entries as a posting-list tuple: one key associated with several heap tuple identifiers.

The fixture builds that second index and inspects leaf items whose `tids` array is present. It observes 228 posting-list tuples. That count is not the count of distinct tenants or matching documents: each posting tuple can represent several references, and one key can need several posting tuples.

Deduplication depends on index/operator-class eligibility and settings. For example, including extra non-key columns changes eligibility; inspect the version's documented restrictions rather than assuming every covering index deduplicates. Compression of repeated index keys also does not deduplicate business rows in the table.

Updates and deletes add another dimension. Old tuple references may remain until they can be cleaned safely. PostgreSQL has B-tree deletion mechanisms that can reduce version churn and avoid some splits, but their success depends on visibility and workload. [3.8.5](QA-3.8.5-vacuum-and-bloat.md#topic-3-8-5) will connect cleanup to snapshots and vacuum.

## 3.8.2.5 An index entry is not proof that the row is visible

A normal index scan follows candidate references to the heap and applies the database's visibility rules. An index-only scan can return values available in the index, but still needs to establish whether the corresponding heap page is all-visible or fetch the heap when that shortcut is unavailable.

The observed range plan is an Index Only Scan. That node name alone does not prove zero heap fetches or zero storage reads. Inspect its Heap Fetches and buffer evidence when that distinction matters. The next units explain snapshots and the visibility map that make the behavior understandable.

Adding an index can also change update cost. If an update changes an indexed value, maintaining the index requires new relevant entries. Some updates to unindexed columns can use heap-only-tuple optimization when the new version fits on the same page. A broad set of indexes can therefore affect write work and opportunities for that optimization, even when a particular request never reads those indexes.

## 3.8.2.6 Inspect the growing structure

Use the disposable PostgreSQL setup and `internals_lab.py` from 3.8.1. Executed with PostgreSQL 18.1, CPython 3.13.11, Psycopg 3.3.10, and the privileged `pageinspect` extension. The script replaces only its named fixture schema, installs the extension if needed, and drops the schema at completion.

Save as `btree_check.py` and run `.venv/bin/python btree_check.py`. The first observation reads the metapage, the index's control-information page. Next, `bt_page_stats` identifies leaves and their sibling links across allocated blocks. Finally, `bt_page_items` exposes posting-list arrays in the repeated-tenant index. These functions expose implementation details for this server version, not a portable SQL index format.

```python file=btree_check.py
from internals_lab import connect,scalar,plan,nodes

with connect() as db:
    db.execute('CREATE EXTENSION IF NOT EXISTS pageinspect')
    db.execute('DROP SCHEMA IF EXISTS storage_tree CASCADE')
    db.execute('CREATE SCHEMA storage_tree')
    db.execute('SET search_path TO storage_tree,public')
    db.execute('CREATE TABLE documents(tenant_id integer,doc_id integer,payload text)')
    db.execute("INSERT INTO documents VALUES(1,1,'Guide')")
    db.execute('CREATE INDEX lookup ON documents(tenant_id,doc_id)')
    small = db.execute("SELECT root,level FROM bt_metap('storage_tree.lookup')").fetchone()
    db.execute("INSERT INTO documents SELECT 1,n,'Guide' FROM generate_series(2,30000) g(n)")
    db.execute('ANALYZE documents')
    large = db.execute("SELECT root,level FROM bt_metap('storage_tree.lookup')").fetchone()
    assert small[1] == 0 and large[1] >= 1
    blocks = scalar(db,"SELECT pg_relation_size('lookup')/current_setting('block_size')::integer")
    leaves = db.execute('''SELECT s.blkno,s.btpo_prev,s.btpo_next
        FROM generate_series(1,%s-1) g(n)
        CROSS JOIN LATERAL bt_page_stats('storage_tree.lookup',g.n) s
        WHERE s.type='l' ORDER BY s.blkno''',(blocks,)).fetchall()
    assert len(leaves)>1 and any(row[2] != 0 for row in leaves)
    query = 'SELECT doc_id FROM documents WHERE tenant_id=1 AND doc_id>=29998 ORDER BY doc_id'
    assert db.execute(query).fetchall() == [(29998,),(29999,),(30000,)]
    actual = plan(db,query)
    assert any(n['Node Type'] in ('Index Scan','Index Only Scan','Bitmap Index Scan') for n in nodes(actual))
    db.execute('CREATE INDEX tenant_groups ON documents(tenant_id)')
    duplicate_blocks = scalar(db,"SELECT pg_relation_size('tenant_groups')/current_setting('block_size')::integer")
    postings = scalar(db,'''SELECT count(*) FROM generate_series(1,%s-1) g(n)
        CROSS JOIN LATERAL bt_page_stats('storage_tree.tenant_groups',g.n) s
        CROSS JOIN LATERAL bt_page_items('storage_tree.tenant_groups',g.n) i
        WHERE s.type='l' AND i.tids IS NOT NULL''',(duplicate_blocks,))
    assert postings>0
    print('root/level small',small,'large',large,'leaf pages',len(leaves),'posting tuples',postings)
    print('range nodes',[n['Node Type'] for n in nodes(actual)],'rows',actual['Actual Rows'])
    db.execute('DROP SCHEMA storage_tree CASCADE')
```

The executed checks observed the level change, multiple linked leaves, three correct range results using an indexed plan, and posting-list entries. A level-0 root became level 1; the scan still returned the same logical key range. No concurrent split, comparative timing, deduplication-disabled layout, crash recovery, or production write-contention experiment was performed.

## 3.8.2.7 Try changing the indexed payload

A teammate proposes adding the entire extracted body to every lookup index so every query can be index-only. What physical questions should you raise?

The larger entries can reduce page capacity and increase index size, cache pressure, and write work. B-tree entries also have size limits; TOAST support for a table value does not mean an arbitrary large value is suitable inside a B-tree entry. Include only the values justified by actual read paths, then inspect the resulting size, plan, visibility behavior, and write cost.

For an investigation variation, compare the tenant-only index with deduplication enabled and disabled on fresh equivalent fixtures. Predict more repeated key material without posting lists, then record actual bytes and leaf statistics. Treat the result as an observation of that build and data distribution, not a universal percentage saving.

A B-tree stays useful by keeping an ordered directory shallow while allowing its pages to change. Its read benefit is inseparable from the page capacity, visibility checks, and write maintenance that preserve that directory.

## Sources

- [PostgreSQL 18: B-Tree Indexes](https://www.postgresql.org/docs/18/btree.html) — balanced structure, implementation, deletion, deduplication, and entry constraints.
- [PostgreSQL 18: pageinspect](https://www.postgresql.org/docs/18/pageinspect.html) — metapage, page statistics, sibling links, and posting-list inspection.
- [PostgreSQL 18: CREATE INDEX](https://www.postgresql.org/docs/18/sql-createindex.html) — index fillfactor, included columns, and deduplication parameters.
- [PostgreSQL 18: Index-Only Scans](https://www.postgresql.org/docs/18/indexes-index-only-scans.html) — visibility-map checks and remaining heap access.
- [PostgreSQL 18: Heap-Only Tuples](https://www.postgresql.org/docs/18/storage-hot.html) — update conditions permitting reduced index maintenance.

Verified on: 2026-12-12
