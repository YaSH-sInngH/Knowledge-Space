<a id="topic-5-3-5"></a>
# 5.3.5 Content delivery network (CDN)

Guide's public help page is fetched by users far from the application region. Sending the same stylesheet and diagram from that region on every visit repeats both network travel and origin work. Keeping a copy closer to the reader seems straightforward. But Guide also serves private Acme documents, and putting those into the same public delivery path would change the security design.

## 5.3.5.1 Move repeated bytes toward the reader

A **content delivery network**, or CDN, operates distributed delivery locations that can serve content on behalf of an origin. The **origin** is the server or storage service from which the CDN obtains a missing object. An **edge location** is a delivery location in that network. Routing determines which edge a request reaches; it should not be assumed to be the geographically nearest one in every situation.

On a cache miss, the edge fetches the help-page image from the origin. On a reusable hit, it returns its stored copy. This extends the caching reasoning in [5.3.4](QA-5.3.4-caching-layers-eviction-and-invalidation.md#topic-5-3-4) across network locations.

```text
reader -> edge cache -> origin on a miss
       <-            <-
reader -> edge cache
       <- stored public asset on a hit
```

The second request can avoid an origin round trip. Its actual latency still depends on network paths, connection setup, object size, cache state, and delivery implementation. We have not measured Guide's latency through any CDN, so there is no fabricated millisecond improvement here.

A CDN is not automatically a database replica. It usually serves objects under an HTTP caching and delivery policy, while Guide's database decides current document state and membership. Conflating these roles makes a fast old copy look like an authoritative current fact.

## 5.3.5.2 Decide what makes two requests equivalent

Take `/help/diagram.svg`. If its response is identical for everyone, path plus the configured host and representation dimensions can identify a reusable result. Now take `/documents/7`. Acme and Beta can have different document 7, and two Acme members may have different permissions. Equal paths do not establish equal permitted responses.

A **cache key** specifies the request dimensions that select one stored representation. In CloudFront, a cache policy can choose headers, cookies, and query strings that participate in that identity. Forwarding a value to the origin is a separate concern from including it in the cache key. A value that changes the origin's response must not be silently excluded from reuse identity.

For example, suppose `?language=fr` changes the help page but the edge ignores that query parameter in its key. The first French response may be reused for an English request. Adding the language dimension corrects that collision. Adding every random tracking parameter instead fragments the cache into almost unique entries. Correctness comes first; then remove dimensions proven irrelevant to representation and serving permission.

Do not solve private-document reuse merely by adding a tenant header. A caller must not be able to choose an unverified tenant identity, and the edge still needs a permission decision on every serving path. For this lesson's Guide design, public immutable assets use shared caching, while private document answers bypass that public cache. A separate private delivery design requires its own explicit authorization policy.

## 5.3.5.3 Publishing and revoking are different operations

Give a public asset a new immutable name, such as `/help/diagram-r2.svg`, when its bytes change. The help page now points to the new name; an old cached asset cannot be confused with the new one. The mutable HTML page itself still needs a freshness policy so readers discover the new reference.

An **invalidation** asks the CDN to stop reusing a stored object. CloudFront documents both invalidation and versioned names. Those are useful publishing tools, but an edge invalidation does not erase bytes already downloaded or control every browser and intermediary cache. If the requirement is urgent access revocation, a filename change is not an access-control mechanism.

For private delivery, CloudFront documents signed URLs and signed cookies. They are credentials allowing access under a configured policy, such as a time interval. Restricting direct origin access matters too; otherwise someone can bypass the edge's policy by using the origin address. A copied still-valid signed URL may remain usable under its policy, so a product requiring immediate membership revocation must design and verify that additional behavior. Do not advertise a five-minute credential as immediate revocation.

The same distinction applies to deleted training or retrieval material: removing a CDN copy is only one part of stopping future use. Guide's authoritative eligibility check must prevent deleted content from entering model context even if some immutable bytes remain cached internally.

## 5.3.5.4 Estimate the benefit without hiding the misses

Use an illustrative workload of 1,000 identical asset requests, a 100-kilobyte asset, and 900 reusable edge hits. Under the simplifying assumption that each of the remaining 100 requests fetches one complete object, origin body transfer is 10,000 kilobytes rather than 100,000. This arithmetic excludes headers, compression, retries, and revalidation responses; it is not a bill or measurement.

A cold deployment can temporarily have many misses. Geographic distribution can also divide reuse across edge caches. An origin must survive plausible miss traffic, or the delivery path must provide a tested shielding and request-coalescing strategy. A high global hit ratio does not show how the worst cold location behaves.

There is no provider configuration or runnable deployment in this conceptual lesson. Verification consisted of reading the first-party policy, private-content, and invalidation documentation. Testing a real setup would require checking response headers, hit and miss behavior, key variations, denied origin bypass, and revocation timing with controlled identities.

## 5.3.5.5 Try finding the unsafe shortcut

A colleague proposes using `/Acme/documents/7/r2.pdf` as a public CDN key because it contains the tenant and revision. Is the design safe?

The name distinguishes bytes but does not establish permission. Anyone who obtains the public URL could retrieve them. Use public caching only for genuinely public material; private delivery requires authenticated serving policy and origin restrictions. Identity and secrecy are different properties.

Now suppose the asset is public but only its HTML reference is updated. Why might a reader still see revision 1? Their cached HTML can still point to the old immutable name. Versioned assets solve byte ambiguity; the referencing document needs an appropriate refresh policy.

A CDN shortens the path to reusable bytes. It does not shorten the reasoning needed to decide which bytes a caller is allowed to receive.

## Sources

- [CloudFront cache keys](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/controlling-the-cache-key.html) — Configured representation dimensions and cache-key tradeoffs.
- [CloudFront private content](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/PrivateContent.html) — Signed delivery credentials and restricting origin bypass.
- [CloudFront invalidation](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/Invalidation.html) — Invalidation versus versioned names and the limits of controlling other caches.

Verified on: 2026-12-15
