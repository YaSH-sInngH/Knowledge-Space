# Chapter 6: The Transformer Architecture

Read this sentence: "The animal didn't cross the street because it was too tired." The word "it" means the animal. Now change the last word: "The animal didn't cross the street because it was too wide." Suddenly "it" means the street. A reader decides this without effort, but a program has to do something specific. It must connect "it" to one particular earlier word, and which word it picks depends on a word that comes after "it".

The recurrent networks of 4.9 handle this badly, for two reasons that compound each other. All the information about the earlier words has to survive being squeezed through a single hidden state, step after step, and the longer the gap, the more of it fades. And the network cannot even begin step *t* until step *t* − 1 is finished, so on a GPU, which is built to do thousands of operations at once, most of the hardware sits idle while the words are processed one at a time.

In 2017 a team at Google proposed throwing out recurrence entirely. Their design, the **transformer**, lets every word look directly at every other word in a single step, and it processes all the words of a sequence at the same time. Nearly every large language model in this book is a descendant. This chapter takes the architecture apart piece by piece: the attention mechanism that does the looking (6.1), how the model knows where each word sits (6.2), the supporting parts that make deep stacks trainable (6.3 to 6.5), the three families of transformer that result (6.6), and finally a working implementation in PyTorch (6.7).

---

## 6.1 Attention mechanism

### The vocabulary

Think of looking something up in a library. You walk in with a question (what you are looking for). Each book has a label on its spine (what it is about) and contents inside (what it will give you). You compare your question against the labels, and the books whose labels match best are the ones whose contents you read. Attention is that process made soft and numerical. Instead of picking the single best book, it reads a blend of all of them, weighted by how well each label matches.

The three roles have standard names. A **query** is a vector that says what the current token is looking for. A **key** is a vector attached to each token that says what it offers to be matched against. A **value** is the vector each token hands over if it gets selected. The comparison between a query and a key is a dot product (Chapter 2.1.2), which is large when the two vectors point in similar directions, and the result is a number called a **score**. A softmax (3.4) turns the row of scores for one query into **attention weights**: positive numbers that sum to 1. The output for that query is the weighted average of all the values, using those weights.

None of this is new to the book, because the encoder-decoder models of 4.10 already used attention to let a decoder look back at the encoder's states. What the transformer adds is that the queries, keys and values all come from the same sequence. That is **self-attention**: each token looks at the other tokens of its own sentence. When the queries come from one sequence and the keys and values from another, as in a translation decoder looking at the encoded source sentence, it is called **cross-attention**.

| | Self-attention | Cross-attention |
|---|---|---|
| Queries come from | The sequence itself | The sequence being produced (a decoder) |
| Keys and values come from | The same sequence | A different sequence (an encoder's output) |
| Typical use | Every layer of a language model | Translation, image captioning, 4.10-style models |

### 6.1.1 Self-attention

Start with a sequence of *T* tokens, each already turned into a vector of *d*model numbers by the embedding table of 5.3. Self-attention does not use those vectors directly as queries, keys and values. It multiplies each one by three learned matrices to create the three roles:

*q = x W_Q,  k = x W_K,  v = x W_V*

Using separate matrices matters because the three roles want different things. What a token is looking for, what it advertises about itself, and what it will contribute if chosen are different questions, and the network learns a different answer to each. The matrices are ordinary weights (4.3) trained by backpropagation along with everything else.

```text
 token vectors: x1  x2  x3
      |  x W_Q            |  x W_K            |  x W_V
      v                   v                   v
   queries Q           keys K              values V
        \                /
         Q K^T / sqrt(d_k)          scores: one row per token (T x T)
                |
        softmax over each row       weights: every row sums to 1
                |
         weights x V                output: one new vector per token,
                                    a blend of all the values
```

**A toy with three tokens.** To make the arithmetic visible, skip the learned matrices and let the queries, keys and values all equal the token vectors themselves: x₁ = (1, 0), x₂ = (0, 1), x₃ = (1, 1). The score between two tokens is their dot product, and the full table of scores is

| | to x₁ | to x₂ | to x₃ |
|---|---|---|---|
| from x₁ | 1 | 0 | 1 |
| from x₂ | 0 | 1 | 1 |
| from x₃ | 1 | 1 | 2 |

Divide by √2 (the reason comes in 6.1.2) and apply a softmax to each row. Row 1 becomes the weights (0.401, 0.198, 0.401): token 1 attends equally to itself and to token 3 (which shares its first coordinate), and least to token 2. Its output is the weighted blend 0.401 × (1, 0) + 0.198 × (0, 1) + 0.401 × (1, 1) = (0.802, 0.599). The three full output rows are (0.802, 0.599), (0.599, 0.802) and (0.752, 0.752), all computed by code. Each token has been replaced by a mixture of the tokens it attends to, so every output vector now contains information about the whole sequence, and that is the entire trick. After one such layer, the vector at the position of "it" can contain a blend of the vector for "animal".

Compare this with the convolutional filters of 4.8. A filter's weights are fixed once training ends, and they apply the same way to every input. Attention weights are different: they are computed fresh from the content of each input, so the same layer behaves differently on different sentences. That is the sense in which attention is dynamic.

### 6.1.2 Scaled dot-product attention

For a whole sequence at once, the queries, keys and values are stacked into matrices *Q*, *K* and *V*, with one row per token, and the entire computation is one line:

*Attention(Q, K, V) = softmax(Q Kᵀ / √d_k) V*

Here *d_k* is the length of the key vectors. The product *Q Kᵀ* is a *T* × *T* table containing every query-key score at once, the softmax is applied along each row, and multiplying by *V* does all the weighted averaging. Writing it as matrix multiplication is what makes it fast: the original paper notes that dot-product attention is much faster and more space-efficient in practice than the older additive form of 4.10, since it can use highly optimized matrix-multiplication code.

The division by √*d_k* is the "scaled" in the name, and it is easy to dismiss as a detail. The original authors suspected that for large *d_k* the dot products grow large in magnitude, pushing the softmax into regions where its gradients are extremely small. The mechanism can be checked directly. If the entries of a query and a key are independent random numbers with mean 0 and variance 1, their dot product has variance *d_k*, so its typical size grows like √*d_k*. I measured it:

| d_k | Standard deviation of q · k | √d_k |
|---|---|---|
| 4 | 2.00 | 2.00 |
| 64 | 8.03 | 8.00 |
| 512 | 22.54 | 22.63 |

Large scores make a softmax nearly one-hot: one key takes almost all of the weight, and the rest receive almost none, so the gradient (4.3) through the others all but vanishes. With 8 keys, I measured the average size of the largest attention weight. Without scaling it was 0.53 at *d_k* = 4, 0.87 at *d_k* = 64 and 0.95 at *d_k* = 512. With the √*d_k* division it stayed near 0.35 at all three sizes, close to what a nearly even spread over 8 keys would give. Scaling keeps the softmax in the range where it can still learn.

The price of letting every token look at every other token is the *T* × *T* table. Doubling the sequence length quadruples it:

| | Self-attention | Recurrent layer |
|---|---|---|
| Computation per layer | n² · d | n · d² |
| Sequential steps | 1 (constant) | n |
| Steps between any two positions | 1 (constant) | up to n |

(n is the sequence length and d the vector width; the table follows the comparison in the original paper.) The last two rows are what the transformer bought: any two words are one step apart, and all positions are computed at once. The first row is what it paid. For a 1,000-token sequence, the score table has 1 million entries per head per layer. For a 100,000-token sequence it has 10 billion entries, and stored in 16-bit numbers that would be 20 gigabytes for a single head in a single layer. Chapter 7.3 (FlashAttention) and Chapter 7.6 (long-context techniques) are largely about getting around that bill.

### 6.1.3 Multi-head attention

A single attention operation produces one weighted average per token, which means one pattern of "who looks at whom". Language needs several patterns at once: a verb attending to its subject, a pronoun to its antecedent, a word to its neighbour. The original paper points out that averaging over attention-weighted positions loses some resolution, and it counters this with **multi-head attention**.

The recipe is to run *h* attention operations in parallel, called **heads**, each with its own matrices *W_Q*, *W_K*, *W_V*. Instead of giving each head the full width, each works in a smaller space of size *d_k* = *d*model / *h*. In the original paper *d*model = 512 and *h* = 8, so each head works with 64 dimensions. The *h* outputs are concatenated back to width 512 and passed through one more matrix, *W_O*, which mixes them.

```text
 x (T x 512) ---> 8 heads, each with its own W_Q, W_K, W_V (512 -> 64)

   head 1 -> (T x 64) --\
   head 2 -> (T x 64) ---\
   ...                      concatenate (T x 512) --> x W_O --> (T x 512)
   head 8 -> (T x 64) ---/
```

The cost is the same as one big head. Written with all heads packed together, the layer has four weight matrices (*W_Q*, *W_K*, *W_V*, *W_O*) of 512 × 512, which is 4 × 262,144 = 1,048,576 parameters without biases, whether the 512 columns are treated as one head or eight. The heads are not extra capacity bought at extra cost; they are a way of carving the same capacity into several independent looks.

I implemented the whole layer in NumPy for a toy size (6 tokens, width 16, 4 heads) and checked the shapes: the weights come out as a stack of 4 tables of 6 × 6, each row summing to 1, and the output is 6 × 16, the same shape as the input. Because the shape is preserved, such layers can be stacked.

What do the heads actually do? The honest answer is "less than the story suggests". Paul Michel, Omer Levy and Graham Neubig took trained translation and BERT models and removed heads at test time. They found that most heads could be removed individually after training without a significant drop in performance. In the translation model, only 8 of 96 heads caused a statistically significant change when removed alone, and half of those 8 actually raised the BLEU score. Some layers could be reduced to a single head. They also found that the encoder-decoder attention layers were much more dependent on having several heads than the self-attention layers, and that removing a large share of heads at once did cause damage. So multi-head attention is valuable in aggregate, and individual heads are often redundant. That is a finding about those particular models, and it does not say that heads are useless, only that you should not assume each one has a neat, distinct job.

### 6.1.4 Causal masking

Now the crucial restriction for language models. A model that generates text predicts each token from the ones before it. But training it efficiently means feeding it a whole sentence at once and asking for a prediction at every position in parallel. If position 3 could attend to position 4, it could read the very token it is supposed to predict, and the training signal would be worthless: the model would learn to copy rather than to predict.

**Causal masking** (also called the look-ahead mask) blocks this. Before the softmax, every score that would connect a token to a later token is set to −∞. A softmax turns −∞ into a weight of exactly 0, so the future contributes nothing, and the remaining weights in each row are renormalized over what is left.

Apply it to the toy. The weight table, with rows meaning "who is looking" and columns "who is seen", becomes:

```text
            sees x1   sees x2   sees x3
 x1 looks [  1.00      0         0    ]
 x2 looks [  0.33      0.67      0    ]
 x3 looks [  0.25      0.25      0.50 ]
```

Token 1 can attend only to itself, so its output is just its own value (1, 0). Token 2 splits between tokens 1 and 2, and token 3, being last, sees everything and is unchanged from the unmasked case. The weights form a lower triangle.

To confirm that the mask does what it promises, I changed a future token in the multi-head code (adding 5 to the vector at position 4 of a 6-token sequence) and compared outputs. With the mask on, the outputs at positions 0 to 3 were identical to before and only position 4 onward changed. With the mask off, even position 0's output changed when a later token changed.

The masking is also what makes training so efficient. A single pass over a sentence of *T* tokens produces *T* predictions at once, one per position, each seeing only its own past, whereas a recurrent network must walk through the tokens one at a time. The paper's decoder combines the mask with output embeddings that are shifted one position to the right, so that the prediction for position *i* can depend only on the known tokens before it. At generation time the situation is different: tokens are produced one at a time, and the keys and values of the tokens already produced never change, so they can be saved and reused (the KV cache of Chapter 10.2).

Models that read rather than write, such as BERT (Chapter 7.1), use attention without a mask so that every token sees the whole sentence in both directions. The difference between masked and unmasked attention is exactly the difference between the decoder-only and encoder-only families of 6.6.

```python
# Untested (PyTorch is not installed in my sandbox). The same computation was
# checked in NumPy above; F.scaled_dot_product_attention fuses scaling, masking and softmax.
import torch
import torch.nn.functional as F
from torch import nn

class CausalSelfAttention(nn.Module):
    def __init__(self, d_model=512, n_heads=8):
        super().__init__()
        assert d_model % n_heads == 0
        self.h, self.dk = n_heads, d_model // n_heads
        self.qkv = nn.Linear(d_model, 3 * d_model, bias=False)   # W_Q, W_K, W_V packed together
        self.out = nn.Linear(d_model, d_model, bias=False)       # W_O

    def forward(self, x):                                  # x: (batch, T, d_model)
        B, T, _ = x.shape
        q, k, v = self.qkv(x).chunk(3, dim=-1)
        q, k, v = (t.view(B, T, self.h, self.dk).transpose(1, 2) for t in (q, k, v))  # (B, h, T, dk)
        y = F.scaled_dot_product_attention(q, k, v, is_causal=True)    # (B, h, T, dk)
        return self.out(y.transpose(1, 2).reshape(B, T, -1))           # concatenate heads, apply W_O
```

### The story: a paper that dispensed with recurrence

The 2017 paper "Attention Is All You Need", by eight authors at Google Brain and Google Research, has an unusually candid contribution note. It records that Jakob Uszkoreit proposed replacing RNNs with self-attention and started the effort to test the idea, and that Noam Shazeer proposed scaled dot-product attention, multi-head attention and the parameter-free position representation of 6.2. The architecture they built used 6 identical layers in the encoder and in the decoder, with a width of 512.

The results made the case. The model reached 28.4 BLEU on the WMT 2014 English-to-German translation task, beating the previous best results, ensembles included, by more than 2 BLEU. And the cost was far lower than for the systems it beat: on the English-to-French task, training took 3.5 days on eight GPUs, which the authors called a small fraction of the cost of the best models in the literature, and the base model reached state-of-the-art translation quality after as little as twelve hours on eight P100 GPUs. The advantage was less about the architecture being smarter than about it being parallel. All positions are processed at once, so the same hardware gets through far more training in the same time, and a team that can train more learns more. That is the thread running from this paper to every large language model in later chapters.

Four misconceptions to clear away. Attention is not a memory in the sense of 4.9: nothing is stored between inputs, and each layer recomputes its weights from the current content. Queries, keys and values are not three separate inputs, because in self-attention they are all computed from the same token vectors by different matrices. Multi-head attention is not eight times the parameters, as the count above shows. And the causal mask is not only a generation-time device. It is applied during training too, because it is what lets one parallel pass act as many next-token prediction examples.

One more property of the computation as written points straight at the next section. Nothing in the formula mentions where a token sits in the sentence: shuffle the input tokens, and unmasked attention shuffles its outputs the same way, with nothing to tell "dog bites man" from "man bites dog". Position has to be put in by hand.

---

## 6.2 Positional information

### The vocabulary

The last section ended on a problem. Attention, as written, treats a sentence as a bag of vectors. I checked it on random data: shuffle the input tokens, and the outputs come back shuffled in exactly the same way, nothing else changed. So "dog bites man" and "man bites dog" produce the same three output vectors, just listed in a different order, and a model built on nothing else cannot tell who bit whom. Word order has to be injected.

A second headache follows from how it is injected. Suppose a model was trained on windows of 2,048 tokens, and someone feeds it a 4,096-token document. Whether it copes, produces gibberish, or fails with an error depends entirely on the position scheme, as this section shows.

Some vocabulary first. A **position** is a token's index in the sequence: 0 for the first token, 1 for the second, and so on. **Absolute** position information says "this token is at position 17". **Relative** position information says "this token is 3 places after that one". The number of positions a model was trained to handle is its **context length** or **context window**, written *L* below. Handling positions beyond *L* is called **extrapolation**, and it is the property that separates the methods.

There are four ways to put position into a transformer, and they differ in where it goes. Two methods add a position vector to the token embedding before the first layer. One rotates the query and key vectors inside every attention layer. The last adds a penalty to the attention scores themselves.

| Method | Where position enters | Extra learned parameters | Extrapolates past L? |
|---|---|---|---|
| Sinusoidal | Added to the input embeddings | None (a formula) | Poorly in practice |
| Learned | Added to the input embeddings | One vector per position | No: no vectors exist beyond L |
| RoPE | Rotates queries and keys in every layer | None | Needs adjustment |
| ALiBi | Subtracted from attention scores | None | Yes, up to a point |

### Sinusoidal encodings

The original transformer used a fixed formula. For position *pos* and each pair of dimensions *i*, the position vector contains a sine and a cosine of the angle *pos* / 10000^(2*i*/*d*). Each pair is a clock hand turning at its own speed: the first pair turns quickly, with a wavelength of about 6 positions, and later pairs turn more slowly, so that the slowest has a wavelength in the thousands of positions (tens of thousands at the width of 512 the paper used). A position is identified by the combination of all the hand angles, rather like the digits of a binary counter, where the lowest digit flips fastest. This vector is **added** to the token embedding of 5.3.

For a tiny width of *d* = 8, the vectors for positions 0 to 4 (computed by code) are:

| pos | pair 0 (fast) | pair 1 | pair 2 | pair 3 (slow) |
|---|---|---|---|---|
| 0 | 0.000, 1.000 | 0.000, 1.000 | 0.000, 1.000 | 0.000, 1.000 |
| 1 | 0.841, 0.540 | 0.100, 0.995 | 0.010, 1.000 | 0.001, 1.000 |
| 2 | 0.909, −0.416 | 0.199, 0.980 | 0.020, 1.000 | 0.002, 1.000 |
| 3 | 0.141, −0.990 | 0.296, 0.955 | 0.030, 1.000 | 0.003, 1.000 |
| 4 | −0.757, −0.654 | 0.389, 0.921 | 0.040, 0.999 | 0.004, 1.000 |

Each position's vector has the same length, √(*d*/2) (here exactly 2), because every sine-cosine pair contributes 1 to the squared length. The first pair swings visibly from one position to the next, and the last barely moves over five positions, which is the "different speeds" idea in numbers. The authors had a reason for this design. For any fixed offset *k*, the vector at position *pos* + *k* is a fixed rotation of the vector at *pos*, pair by pair, and I confirmed the identity numerically. They hypothesized that this would make it easy for the model to learn to attend by relative offset. They also hoped it would let the model handle sequences longer than those seen in training. They report that learned position vectors, the alternative below, produced nearly identical results, and they kept the sinusoidal version for the extrapolation hope.

That hope was later tested. Ofir Press and colleagues found that in practice the sinusoidal method has very limited extrapolation ability: their model could not extrapolate to more than a few dozen tokens beyond the length it was trained on.

### Learned positional embeddings

The simplest alternative is to make the position vectors parameters. Build a table with one row per position up to a maximum length *L*, initialize it randomly like the token table of 5.3, add the row for each position to the token embedding, and let backpropagation train it. Many early large models, GPT-3 among them, used this approach.

Its limit is built into its shape. The table has *L* rows, so there is no vector for position *L* + 1. In a toy table with 8 rows, asking for position 9 raises an index error, and the ALiBi paper notes the same thing in general terms: a learned embedding has no way of encoding positions beyond *L*. It cannot extrapolate at all, so the context length is fixed at the moment training begins.

### RoPE: rotary position embeddings

Both methods so far add a position vector to the input and then hope attention figures out the relationships. Rotary position embedding, or **RoPE**, proposed by Jianlin Su and colleagues in the 2021 RoFormer paper, builds position into the attention computation itself. It treats the query and key vectors as a set of two-dimensional pairs and **rotates** each pair by an angle proportional to the token's position. A token at position *m* has its query rotated by *m* times a base angle (a different base angle for each pair), and a token at position *n* has its key rotated by *n* times the same angles. Only the queries and keys are rotated, and it happens in every layer, with no learned parameters.

The effect shows up in the dot product, the score of 6.1. Rotating one vector by angle *a* and another by angle *b* and taking their dot product gives something that depends only on the difference *a* − *b*. So the score between positions *m* and *n* depends on the content of the two tokens and on the offset *n* − *m*, and on nothing else. The RoFormer paper puts it as encoding absolute position with a rotation matrix while building explicit relative-position dependence into self-attention. I verified it with random 16-dimensional vectors:

| Query position | Key position | Offset | Score |
|---|---|---|---|
| 3 | 7 | 4 | −0.1649 |
| 10 | 14 | 4 | −0.1649 |
| 3 | 9 | 6 | −0.6192 |

The two pairs with an offset of 4 give the same score to six decimal places, even though they sit at different absolute positions, and a different offset gives a different score. Rotation also preserves the length of a vector, which I confirmed, so position changes the direction of queries and keys without changing their size.

```python
# Tested: the relative-position property in the table above
import numpy as np

def rope(vec, pos, base=10000.0):
    """Rotate each consecutive pair of numbers in vec by pos * theta_i."""
    d = len(vec)
    theta = pos / base ** (2 * np.arange(d // 2) / d)     # one angle per pair
    a, b = vec[0::2], vec[1::2]
    out = np.empty_like(vec)
    out[0::2] = a * np.cos(theta) - b * np.sin(theta)
    out[1::2] = a * np.sin(theta) + b * np.cos(theta)
    return out

rng = np.random.default_rng(0)
q, k = rng.normal(size=16), rng.normal(size=16)
print(rope(q, 3) @ rope(k, 7), rope(q, 10) @ rope(k, 14))   # equal: same offset of 4
```

RoPE has become the mainstream choice: recent work describes it as the dominant position method in LLMs such as Llama and Qwen. Its one tunable is the **base** (10,000 in the formula above), which sets how fast each pair rotates. A larger base makes the slow pairs even slower, and the point of a slow pair is to tell far-apart positions from each other without wrapping around. For a head size of 128, the slowest-rotating pair completes one full turn every 54,410 tokens with a base of 10,000, and every 2.56 million tokens with a base of 500,000 (computed from the formula).

That is exactly the knob Meta turned. The Llama 3 team raised the base to 500,000 to better support long contexts. They pre-trained the 405B model on 15.6 trillion tokens with an 8,000-token window, and only then extended it to 128,000 tokens, in six increments, in the final stages of pre-training. Their stated reason for waiting ties back to 6.1: the compute in the attention layers grows quadratically with sequence length, so training on long sequences from the start would have been wasteful. A later study of long-context training found that keeping the original 500,000 base while extending to long contexts caused a significant performance drop, and that increasing the base further helped, which shows that the base has to be adjusted again as the window grows.

### ALiBi: attention with linear biases

The simplest idea of all is to skip the position vectors entirely. **ALiBi**, from Press, Smith and Lewis in 2021, leaves the token embeddings untouched. Instead, it subtracts a penalty from each attention score, proportional to the distance between the two tokens: *score(i, j) = q · k − m × |i − j|*, where *m* is a fixed slope, different for each head. Nearby tokens are penalized little and distant ones a lot, a built-in bias toward recent context. The slopes are not learned. For 8 heads they form a geometric sequence, 1/2, 1/4, 1/8 down to 1/256.

For one head with a slope of 0.5 and five tokens, the bias matrix (rows are the token looking, columns the token seen, with the causal mask of 6.1 shown as −∞) is:

```text
 looks at:   x1     x2     x3     x4     x5
 x1        [ 0     -inf   -inf   -inf   -inf ]
 x2        [-0.5    0     -inf   -inf   -inf ]
 x3        [-1.0   -0.5    0     -inf   -inf ]
 x4        [-1.5   -1.0   -0.5    0     -inf ]
 x5        [-2.0   -1.5   -1.0   -0.5    0   ]
```

If the last token's raw scores for all five positions were equal, the bias alone would give weights of 0.43, 0.26, 0.16, 0.10 and 0.06 from nearest to farthest. The pull toward recent tokens is strong, but not absolute, since a strong content match can still overcome the penalty.

The payoff is extrapolation. In the ALiBi paper, a 1.3-billion-parameter model trained on sequences of 1,024 tokens, tested on 2,048, matched the perplexity of a sinusoidal model trained on 2,048 tokens, while training 11 percent faster and using 11 percent less memory. Performance peaked at around twice the training length and stayed strong even at 10,000 tokens. At the time, the rotary method improved on sinusoidal extrapolation but still did not achieve satisfying results.

Which is best? There is no clean winner, and the evidence is mixed. A study by the BigScience team, comparing position methods in one controlled setup, scored ALiBi highest on its zero-shot benchmark average (43.70, against 41.71 for learned, 41.46 for rotary and 41.23 for no position information at all). The fact that the no-position baseline stayed competitive is itself a surprise. One plausible reason is that in a causal model (6.1.4) each token can count how many tokens precede it, so some position information leaks in through the mask [Unverified]. That study is a single setup at one scale, and RoPE with careful base tuning has become the most common choice in the open models since. Treat the choice as an engineering trade-off between simplicity, extrapolation and what the surrounding ecosystem supports.

Four misconceptions to clear away. Position information is not always added once at the input: RoPE and ALiBi act inside every attention layer. A model's "context length" is not simply a setting; it is a property of how it was trained, and exceeding it can degrade quality badly or fail outright. RoPE is not purely relative, since it rotates by absolute position and merely yields relative dependence in the score. And a longer window is never free, because of the quadratic cost from 6.1.

Attention can now see both content and position, which is the central mechanism of the transformer. What remains is the supporting cast that makes dozens of such layers trainable, beginning with how information and gradients are carried from one layer to the next.

---

## 6.3 Residual connections

### The vocabulary

Here is a small puzzle of the sort engineers actually face. A trained language model has dozens of layers, and you want to add one more. In the plain stacked networks of 4.1, every layer takes the previous layer's output and replaces it with something new, so a freshly added layer with random weights would scramble everything the earlier layers had built. Training would have to start over. But suppose the new layer only contributes an *addition* to what already arrives, and suppose that addition starts out as zero. Then the model with the new layer behaves exactly like the model without it, and training can begin from the position already reached. The whole architecture of a transformer is organized around that second idea.

The idea has a name from 4.8, where it rescued very deep convolutional networks: the **residual connection** (also called a skip connection). A block that would normally compute *x ↦ F(x)* computes *x ↦ x + F(x)* instead, so the input is carried around the block unchanged, and the block only has to supply a correction. This section tells the transformer's version of that story, so refer back to 4.8 for the original motivation (the degradation problem of very deep plain networks) and to 4.5 for where normalization sits.

A transformer layer has two **sublayers**: a multi-head attention sublayer (6.1) and a feed-forward sublayer (6.5). Each is wrapped in a residual connection. The vector that travels through the whole network for each token, with every sublayer adding to it, is called the **residual stream**. Researchers who study the internals of transformers describe it as a shared channel: each sublayer **reads** from the stream by applying a linear projection to it, computes something, and **writes** back by adding the result in. The width of the stream is the model width, *d*, which is 4,096 in Llama 3 8B, so every piece of information that passes from one layer to a later layer has to fit in those numbers per token.

Two layouts for the normalization (4.5, and the subject of 6.4) are in use. In the original **Post-LN** design the normalization comes after the addition, and in the **Pre-LN** design now common in large models, the normalization sits inside the branch, so that the stream itself is a clean, un-normalized running total:

```text
 Pre-LN sublayer (one of two in each transformer layer)

   stream in
     |-----------------.
     |                 v
     |            [normalize]
     |                 |
     |             [sublayer]      attention (6.1) or feed-forward (6.5)
     |                 |
     '------> (+) <----'
               |
          stream out
```

### At the whiteboard

**The stream as a running total.** Apply the rule *x* ← *x* + *F*(*x*) layer after layer and the final result unrolls into a sum. Take a two-number stream starting at *x*₀ = (1, 2), and suppose three sublayers write the corrections (0.1, −0.2), (0.3, 0.1) and (−0.05, 0.2). The stream goes (1, 2) → (1.1, 1.8) → (1.4, 1.9) → (1.35, 2.1), which is exactly *x*₀ plus the sum of the three contributions. In a real transformer, each correction depends on the stream at that point, so the pieces are not independent, but the bookkeeping is the same: the output is the original token embedding plus everything every attention head and feed-forward block wrote along the way. For this reason, the original token embedding of 5.3 is still present, untouched, in the final vector. Nothing in a plain stack can promise that.

```text
 one token's stream:

 x0 --(+)--(+)--(+)--(+)-- ... --(+)--> x_final
      ^    ^    ^    ^          ^
    attn1 mlp1 attn2 mlp2      mlp_N        each one reads the stream,
                                            then adds its own contribution
```

**Why the starting scale matters.** Addition has a side effect: contributions accumulate, so the stream grows with depth. I measured this with a stack of blocks, each with a ReLU feed-forward branch of the 4.4 type, a stream width of 256 and input of rms 1. When the branch output is as large as its input, the stream's squared size doubles at every block, so its rms doubles every two blocks. The measured rms was 8.3 after 6 blocks, 67 after 12 and 4,766 after 24, against the predicted 8, 64 and 4,096. Scale each branch's output by 1/√*L*, where *L* is the number of blocks, and the stream stays tame: the rms was about 1.6 at all three depths (theory predicts √*e* ≈ 1.65). And if the branch's output is zeroed at the start, the stream is exactly the identity, rms 1.00, which is the "new layer changes nothing" property from the opening puzzle. This is what GPT-2's rule of scaling residual weights by 1/√*N* (4.4) accomplishes, and the same reasoning is behind initializing the last projection of each sublayer to small values, which some implementations do.

```python
# Tested: the growth numbers quoted above (width 256, seed 0)
import numpy as np
rng = np.random.default_rng(0)
relu = lambda z: np.maximum(0, z)
d = 256

def run(L, scale_out, x):
    for _ in range(L):
        W1 = rng.normal(size=(d, d)) * np.sqrt(2 / d)               # He init, keeps the branch input's size
        W2 = rng.normal(size=(d, d)) * np.sqrt(1 / d) * scale_out   # scale_out = 1: branch as large as its input
        x = x + relu(x @ W1) @ W2                                   # the residual connection
    return x

x_in = rng.normal(size=(512, d))
rms = lambda a: float(np.sqrt((a ** 2).mean()))
print(rms(run(24, 1.0, x_in)))                  # about 4,800: doubles every two blocks
print(rms(run(24, 1 / np.sqrt(24), x_in)))      # about 1.6: stays tame
print(rms(run(24, 0.0, x_in)))                  # 1.0: zeroed branches give the identity
```

**The gradient view.** In the backward pass (4.3), the derivative of *x* + *F*(*x*) with respect to *x* is 1 + *F*′(*x*), and the "1" is a path that carries the gradient straight from the loss to every layer without being multiplied by any weights. Early layers therefore receive a direct signal. This is the scalar toy from 4.8 grown into a whole architecture.

**Another picture: many short paths.** Because every sublayer can be skipped or used, a stack of *N* residual blocks contains 2ᴺ distinct routes from input to output, and most of them are short. Andreas Veit and colleagues examined trained residual image networks and found that removing a single layer at test time did not noticeably affect performance, and that deleting layers or reordering them had only a modest, smooth effect. They concluded that residual networks behave like ensembles of many relatively shallow networks, with the effective paths being fairly short. That finding is about image networks of 2016. Whether it carries over to a large language model, where layers are more specialized, is a separate question, and it is a reason not to treat any individual layer as sacred.

**A realistic block.** Written in code, the whole idea is the two lines containing `x + ...`:

```python
# Untested (PyTorch is not installed in my sandbox). A Pre-LN transformer block;
# attn and mlp are the sublayers of 6.1 and 6.5, each mapping (batch, T, d) to (batch, T, d).
import torch
from torch import nn

class Block(nn.Module):
    def __init__(self, d, attn, mlp):
        super().__init__()
        self.norm1, self.norm2 = nn.LayerNorm(d), nn.LayerNorm(d)
        self.attn, self.mlp = attn, mlp

    def forward(self, x):                        # x: the residual stream
        x = x + self.attn(self.norm1(x))         # read, compute, write back
        x = x + self.mlp(self.norm2(x))
        return x
```

### The research thread: reading the stream, and rewiring it

The residual stream picture is more than a convenient description. In their 2021 paper "A Mathematical Framework for Transformer Circuits", Nelson Elhage and colleagues at Anthropic used it as the basis for reverse-engineering what small transformers actually compute. They observed that each layer adds its result into the stream, that both attention and MLP layers read their input from it by a linear projection and write back by adding a linear projection, and that the stream is therefore a communication channel through which a head in one layer can pass information to a head in a much later one. Their analysis worked on models of two layers or fewer with attention only, and they say plainly that the MLP layers of a full-scale transformer were much harder to understand. It is a framework, not a complete explanation of large models.

The newest work goes the other way and questions the plain additive stream itself. In 2024 a ByteDance team introduced **hyper-connections**, offered as an alternative to residual connections. Instead of one stream with a fixed weight of 1 on the skip path, the network keeps several parallel streams and learns how strongly to connect features across depth and how to mix the streams, which lets it rearrange layers sequentially or in parallel. They report significant improvements in pretraining experiments on dense and sparse language models. A follow-up, manifold-constrained hyper-connections (mHC, 2026), adds geometric constraints on how the streams may mix, and a March 2026 analysis notes that standard interpretability tools assume a single residual stream, so they do not carry over directly to these multi-stream designs. These are research results on specific models and settings, and the transformer block in the rest of this chapter, like most deployed models, still uses the plain additive stream.

Four misconceptions to clear away. A residual connection is not only a gradient trick; it is also what makes the stream a shared channel and makes adding a layer safe. Layers do not each "transform the representation" in turn: in the stream view they each add an increment, and the final vector is a sum. A residual layer is not necessarily doing little just because it is an addition, since the corrections can add up to a large change. And the stream is not free to grow: as the measurements show, additive contributions accumulate, which is why a transformer needs the normalization layers of the next section.

The stream's size has to be kept in check as hundreds of contributions pile into it, and the tool for that, together with the question of where to place it, is what 6.4 takes up.

---

## 6.4 Layer normalization (LayerNorm, RMSNorm)

### The vocabulary

A team scales a vision transformer up toward 22 billion parameters, and the training run behaves well for the first few thousand steps. Then the loss diverges. The Google researchers who hit this in 2023 traced it to extremely large values in the attention logits, the scores of 6.1, which pushed the attention weights toward one-hot, so that each token attended to a single other token with almost no spread. Nothing was wrong with the data or the code. The numbers inside the network had simply drifted to a scale at which the softmax could no longer learn.

6.3 ended on the same worry from a different direction: the residual stream is a running total, and totals grow. Keeping scales under control is the job of **normalization layers**. 4.5 introduced LayerNorm and RMSNorm as tools, so this section assumes that vocabulary and looks at what is specific to transformers: the exact recipes, what each one gives up, where it is placed, and the extra normalization that large models now add.

The two recipes, with *x* the stream vector of one token (all *d* numbers), are:

*LayerNorm(x) = γ ⊙ (x − μ) / √(σ² + ε) + β*

*RMSNorm(x) = γ ⊙ x / √(mean(x²) + ε)*

LayerNorm subtracts the average of the numbers (μ), divides by their standard deviation (σ), and then applies a learned scale γ and a learned shift β, one pair of numbers per dimension. RMSNorm skips the subtraction and the shift: it divides by the root mean square, the typical size of the entries, and keeps only the learned scale γ. The ε is a tiny constant (such as 0.000001) that prevents division by zero. In both cases the statistics are computed within a single token's vector, so no token depends on any other, the property that made them suitable for transformers in 4.5.

Two invariances tell the recipes apart. **Re-scaling invariance** means multiplying the input by a constant leaves the output unchanged, and **re-centering invariance** means adding a constant to every entry leaves it unchanged. I checked both on a random vector:

| Test | LayerNorm | RMSNorm |
|---|---|---|
| Output unchanged if the input is multiplied by 3 | Yes | Yes |
| Output unchanged if 5 is added to every entry | Yes | No |
| Same output when the input already has mean zero | Same | Same |

Zhang and Sennrich proposed RMSNorm in 2019 on the hypothesis that the re-centering is dispensable and the re-scaling does the useful work. They found RMSNorm performed comparably to LayerNorm while reducing running time by 7 to 64 percent, depending on the model. The saving comes from skipping one pass over the data (the mean) and the shift, and not from storing fewer parameters: at width 4,096, a LayerNorm has 8,192 learned numbers and an RMSNorm has 4,096, tiny beside the 16.8 million entries of a single 4,096 × 4,096 weight matrix. This is why recent large language models, such as the Llama family of 4.5, tend to use RMSNorm.

### At the whiteboard

**The recipes on a toy vector.** For *x* = (2, 4, 6, 8), the mean is 5 and the standard deviation is 2.236, so LayerNorm (with γ = 1, β = 0) gives (−1.342, −0.447, 0.447, 1.342), the same numbers as in 4.5. The root mean square is √30 = 5.477, so RMSNorm gives (0.365, 0.730, 1.095, 1.461). LayerNorm has centered the vector, and RMSNorm has only resized it, which is why the first has mean zero and the second does not. For an input whose entries already average zero, the two outputs match, so the re-centering matters only when the stream drifts away from zero mean.

```python
# Tested: the properties in the table above
import numpy as np
eps = 1e-6

def layernorm(x):                       # center, then scale (gamma = 1, beta = 0)
    return (x - x.mean(-1, keepdims=True)) / np.sqrt(x.var(-1, keepdims=True) + eps)

def rmsnorm(x):                         # scale only
    return x / np.sqrt((x ** 2).mean(-1, keepdims=True) + eps)

x = np.random.default_rng(0).normal(size=8)
print(np.allclose(layernorm(x + 5), layernorm(x)))   # True : re-centering invariant
print(np.allclose(rmsnorm(x + 5), rmsnorm(x)))       # False: not re-centering invariant
print(np.allclose(rmsnorm(3 * x), rmsnorm(x)))       # True : re-scaling invariant
```

**A practical trap: precision.** Large models do much of their arithmetic in 16-bit numbers, whose largest value is about 65,500. Normalization squares the entries, and squaring an entry of 300 gives 90,000, which overflows a 16-bit float to infinity (I confirmed this) but is perfectly fine in 32 bits. Implementations therefore typically convert the vector to 32-bit numbers for the normalization arithmetic and convert back afterward.

```python
# Untested (PyTorch is not installed in my sandbox). A typical RMSNorm layer.
import torch
from torch import nn

class RMSNorm(nn.Module):
    def __init__(self, d, eps=1e-6):
        super().__init__()
        self.weight = nn.Parameter(torch.ones(d))        # the learned scale, gamma
        self.eps = eps

    def forward(self, x):
        xf = x.float()                                   # do the arithmetic in 32-bit
        xf = xf * torch.rsqrt(xf.pow(2).mean(-1, keepdim=True) + self.eps)
        return (xf * self.weight).type_as(x)             # return in the original precision
```

### Where the norm goes, and what that costs

4.5 described Post-LN, in which the norm follows each residual addition, and Pre-LN, in which the norm sits inside the branch so that the stream stays an unnormalized running total (6.3). Pre-LN trains stably and is now the common choice, and a Pre-LN model also ends with one more norm on the final stream before the unembedding matrix of 5.3, because the stream itself was never normalized.

Pre-LN has a side effect, which a 2025 paper by Wenfang Sun and colleagues named the **curse of depth**. Because each branch receives a normalized input, its output has roughly the same size at every layer, no matter how big the stream has become, and these contributions keep adding up. I simulated it with 48 random blocks of width 256: the stream's rms rose from 1.00 at the start to about 7.1 at the end, close to √49, and the size of each block's contribution relative to the stream fell from about 1.03 at the first block to 0.47 at the fourth, 0.28 at the twelfth and 0.14 at the last. Late blocks are adding a small correction to a large stream, so each one changes the output less and less. Sun and colleagues argue that in real Pre-LN models the output variance grows exponentially with depth, which makes the derivative of deep blocks close to an identity matrix, so these blocks barely contribute. Their pruning experiments on LLaMA2-7B and 13B, Mistral-7B, DeepSeek-7B and Qwen-7B found that many deep layers could be removed with little loss, and a related analysis found that models, including Qwen3, were surprisingly resilient to removing deeper layers, with the number removable growing with model size. They propose **LayerNorm Scaling**, which multiplies each layer's norm output by 1/√ℓ (ℓ being the layer's index), and report better pretraining results in models from 130 million to 7 billion parameters. A caution on my own toy: when I tried a similar 1/√ℓ scaling on the branch, it kept the stream much smaller (final rms 2.3 instead of 7.1), but it did not make late blocks matter more, so the toy cannot illustrate why the paper's fix helps. The claim rests on the paper's analysis of trained models, not on my simulation, and a single paper's remedy is not settled practice.

The placement question has other answers too. The Peri-LN design of 4.5 normalizes both before and after each sublayer, which a January 2026 paper credits with suppressing variance spikes but notes costs extra normalization work. So the layout of norms is an active design choice, not a solved one.

### QK-Norm: normalizing the attention inputs themselves

Back to the opening headache. A softmax over logits with a large spread produces nearly one-hot weights, and the gradient through such a softmax all but vanishes (6.1.2). The √*d_k* division of 6.1 only handles the case where the queries and keys have typical size. Nothing stops the learned projection weights from growing so that the logits explode anyway. The fix proposed by Gilmer and colleagues and used in ViT-22B was to apply LayerNorm to the queries and keys before their dot product. In the Google paper, this prevented divergence in an 8-billion-parameter model that otherwise diverged after a few thousand steps. They also dropped bias terms from the projections and from the normalization layers, which raised hardware utilization by about 3 percent.

I demonstrated the mechanism with 64-dimensional queries and 8 keys, scaling the entries by 1, 10 and 100 to mimic growing weights. Without normalization, the average largest attention weight was 0.35, 0.99 and 1.00: at the larger scales the attention is essentially one-hot. With the queries and keys normalized first, it stayed at 0.35, 0.36 and 0.36 at every scale. Normalization removes the one degree of freedom that let the logits run away.

The technique has since spread. According to the Gemma 3 technical report, as quoted in a QK-norm explainer, Google replaced the soft-capping of Gemma 2 (a squashing function applied to attention logits) with QK-norm, and the Qwen 3 report says it removed the QKV bias of Qwen 2 and introduced QK-Norm for stable training. Modern implementations typically use RMSNorm for this step, and apply it to the projected queries and keys just before the rotary rotation of 6.2.

Four misconceptions to clear away. RMSNorm is not LayerNorm "without parameters"; it keeps the learned scale and loses the shift and the centering. Pre-LN is not simply better than Post-LN: it is more stable to train, and it can leave the deepest layers doing little. A normalization layer does not fix every instability, and it took QK-norm in addition to LayerNorm to train ViT-22B. And normalization is not free: it adds memory traffic at every layer, which is part of why people keep looking for cheaper layouts.

With the stream kept in a sane range, the remaining sublayer to open up is the one that does most of a transformer's arithmetic, the feed-forward block of 6.5.

---

## 6.5 Feed-forward layers

### The vocabulary

Suppose you have to shrink a language model, or find the parameters that hold a wrong fact, or simply estimate what a training run will cost. The first question is where the parameters actually are. Most people point at attention, since it is the famous part. Count them in Llama 3 8B and you get a surprise: in each layer, attention has 41.9 million weights and the other sublayer, the one this section is about, has 176.2 million. The unglamorous half is more than four times larger.

That other sublayer is the **feed-forward network** (FFN), also called the MLP (multilayer perceptron, 4.1) block. It is two or three dense layers with an activation function (4.2) in between, and it is applied to each token separately. Where attention moves information between tokens, the feed-forward network processes each token's vector on its own. That is the division of labour in a transformer layer: attention mixes across positions, the FFN transforms within one.

The standard shape widens and then narrows again. The first matrix, the **up-projection**, expands the *d*-dimensional stream vector to a larger **hidden width** *d*ff (also called the intermediate size). An activation function is applied to those *d*ff numbers. The second matrix, the **down-projection**, shrinks the result back to *d* so that it can be added into the residual stream (6.3). In the notation of this chapter, with *x* a row vector:

*FFN(x) = activation(x W₁ + b₁) W₂ + b₂*

The original transformer used a ReLU, with *d* = 512 and *d*ff = 2,048, an expansion factor of 4. The term **position-wise** in the original paper's name for this layer means exactly the property above: the same weights are applied to every position independently, so each token's output depends only on that token's own input.

Modern models usually use a **gated** version, introduced in 4.2 as SwiGLU. It has three matrices instead of two: a gate and an up-projection that both read the input, and a down-projection:

*FFN(x) = (SiLU(x W_gate) ⊙ (x W_up)) W_down*

The gate decides, number by number, how much of the up-projected value gets through (⊙ is element-wise multiplication). Because there is a third matrix, the hidden width is often reduced to keep the parameter count comparable. A classic FFN has 2 × *d* × 4*d* = 8*d*² weights, and a three-matrix FFN with *d*ff = (8/3)*d* has the same 8*d*², which is where the "two-thirds of 4*d*" of 4.2 comes from.

### At the whiteboard

**A tiny feed-forward layer, read as a memory.** Take *d* = 2 and a hidden width of 4, where the four columns of *W₁* are (1, 0), (0, 1), (1, 1) and (−1, 1), and the four rows of *W₂* are (1, 0), (0, 1), (0.5, 0.5) and (−1, −1). Feed in *x* = (1, −1). Each hidden unit computes a dot product between *x* and its column, the column acting as a **key**: the match scores are (1, −1, 0, −2). The ReLU zeroes the negatives, leaving (1, 0, 0, 0), so only the first key fired, and the output is the first row of *W₂* (the **value**), namely (1, 0). Now feed in *x* = (1, 1): the scores are (1, 1, 2, 0), all non-negative, and the output is 1 × (1, 0) + 1 × (0, 1) + 2 × (0.5, 0.5) + 0 × (−1, −1) = (2, 2). The layer is a bank of pattern detectors (the keys), each of which, when it fires, adds its own stored vector (its value) to the output, with strength proportional to how well it matched.

```text
 x --> [W1 columns = keys] --> match scores --> activation --> a (d_ff numbers)
                                                                   |
 output = a1*v1 + a2*v2 + ... + a_dff*v_dff   <-- [W2 rows = values]
          (a weighted sum of stored vectors; most a_i are zero or small)
```

**Position-wise means no mixing.** I ran a layer with random weights on 5 tokens at once and then on each token separately: the results were identical. And when I changed the vector of token 3, the outputs of tokens 0, 1, 2 and 4 stayed the same. Compare 6.1.4, where changing a *future* token left earlier outputs alone only because of the mask. For the FFN, no mask is needed.

**Where the parameters are.** First the original transformer (width 512, hidden width 2,048): attention has 4 × 512² = 1,048,576 weights per layer and the FFN has 2 × 512 × 2,048 = 2,097,152, so the FFN holds two-thirds. Geva and colleagues cite the same two-thirds figure for transformer language models in general. Now a modern model, with every dimension taken from Llama 3 8B's published configuration (width 4,096, hidden width 14,336, 32 layers, 32 attention heads, 8 key-value heads, no biases, separate input and output embedding tables of 128,256 rows):

| Component | Parameters |
|---|---|
| Attention in one layer | 41,943,040 |
| Feed-forward in one layer (gate, up, down) | 176,160,768 |
| Two norms in one layer | 8,192 |
| One layer in total | 218,112,000 |
| 32 layers | 6,979,584,000 |
| Input and output embedding tables (5.3) | 1,050,673,152 |
| Final norm | 4,096 |
| **Total** | **8,030,261,248** |

The total comes to just over 8 billion, which matches the model's name, a reassuring check that the accounting is right. The feed-forward layers make up 81 percent of each layer and 70 percent of the entire model. The attention figure is small partly because Llama 3 shares keys and values across groups of heads (grouped-query attention, Chapter 7.2), which is why its key and value matrices are 4,096 × 1,024 instead of 4,096 × 4,096.

Two details are worth noticing. The hidden width is 3.5 times the model width, not the 8/3 that would match the classic parameter budget, so this FFN is deliberately larger: its three matrices hold 10.5 *d*² weights, against 8 *d*² for the classic design. And since a forward pass costs about two arithmetic operations per weight per token (4.3), the 7 billion non-embedding weights imply roughly 14 billion operations per token, most of them spent inside the feed-forward layers. When people say transformers are "memory-hungry" or "compute-hungry", this is mostly the FFN talking.

```python
# Tested: the toy layer above and the parameter table (Llama 3 8B configuration values)
import numpy as np
relu = lambda z: np.maximum(0, z)

W1 = np.array([[1, 0, 1, -1], [0, 1, 1, 1]], float)                 # columns = keys
W2 = np.array([[1, 0], [0, 1], [0.5, 0.5], [-1, -1]], float)        # rows = values
print(relu(np.array([1., 1.]) @ W1) @ W2)                           # [2. 2.]

d, dff, L, kv_heads, heads, V = 4096, 14336, 32, 8, 32, 128256
attn = 2 * d * d + 2 * d * (d // heads * kv_heads)                  # Wq, Wo and the smaller Wk, Wv
ffn  = 3 * d * dff                                                   # gate, up, down
layer = attn + ffn + 2 * d
print(L * layer + 2 * V * d + d)                                     # 8030261248
```

```python
# Untested (PyTorch is not installed in my sandbox). The gated FFN used in Llama-style models.
import torch.nn.functional as F
from torch import nn

class SwiGLU(nn.Module):
    def __init__(self, d, d_ff):
        super().__init__()
        self.gate = nn.Linear(d, d_ff, bias=False)
        self.up   = nn.Linear(d, d_ff, bias=False)
        self.down = nn.Linear(d_ff, d, bias=False)

    def forward(self, x):                              # x: (batch, T, d)
        return self.down(F.silu(self.gate(x)) * self.up(x))
```

### What do these layers do? A research story, and a caution

Since the FFN holds most of the weights, researchers have asked what it stores. In 2021 Mor Geva and colleagues made the memory reading above precise. Their paper points out that feed-forward layers hold two-thirds of a transformer's parameters yet were under-explored, and shows that they behave like key-value memories: each key correlates with textual patterns in the training data, and each value induces a distribution over the output vocabulary. The patterns are human-interpretable, with lower layers tending to capture shallow patterns and upper layers more semantic ones, and the values in upper layers tend to concentrate probability on the tokens likely to come right after the pattern. A layer's output is a composition of its memories, and the final prediction is built up gradually across layers through the residual connections of 6.3.

The next step was to look for where facts live. Kevin Meng, David Bau and colleagues used causal tracing, an intervention method that finds which activations are decisive for a prediction, on a GPT-style model. They found a distinct set of steps in middle-layer feed-forward modules that mediate factual predictions while the model processes the subject of a sentence. To test that, they edited one fact by changing the weights of a single feed-forward matrix with a rank-one update (the method is called ROME), and found it effective on a standard editing benchmark. Their results confirmed an important role for mid-layer feed-forward modules in storing factual associations.

That is not the final word. A 2024 paper by Jingcheng Niu and colleagues argues that the thesis that these modules store knowledge is, at best, an oversimplification: what the modules store, they propose, are complex "token expression patterns", and editing methods like ROME alter token associations only superficially, in ways that are inconsistent across different ways of expressing a fact. A separate line of work reported that how well an edit works in a given layer is not a reliable guide to where a fact is stored. So "the FFN is the model's memory" is best treated as a productive working hypothesis. It is well supported as a description of pattern detection and output-promotion, and much less settled as a claim about factual knowledge.

The feed-forward layer's size also explains a major architecture trend. Because it is the biggest block of weights, replacing the single FFN with many smaller ones, of which a router picks only a few for each token, adds capacity without adding much computation per token. That is the mixture-of-experts design of Chapter 7.4.

Four misconceptions to clear away. The FFN is not "just a non-linearity between attention layers": it is the largest part of the model. It does not mix tokens, as the test above shows. The expansion factor of 4 is a convention rather than a law, since gated designs and modern models use other ratios (Llama 3 8B uses 3.5 with three matrices). And "the FFN stores the model's knowledge" is a hypothesis that remains contested.

All the parts of a transformer layer are now on the table: attention to move information between tokens, position information, residual connections, normalization, and the feed-forward block. What remains is how they are assembled into complete models, and the three arrangements that dominate practice are the subject of 6.6.

---

## 6.6 Encoder-only, decoder-only and encoder-decoder variants

### The vocabulary

Three teams each need a transformer. One is building a spam classifier, one a chatbot, and one a translation engine. All three have read the same paper and are using the same ingredients from this chapter: attention, position information, residual connections, normalization and feed-forward layers. Yet the architecture each should choose is different, and a part of a retrieval-augmented generation system (Part IV) makes the point sharply: the component that turns documents into searchable vectors and the component that writes the final answer are usually built from different families.

The families differ in only two things: which tokens each token may attend to, and whether there are one or two stacks. Start with the two kinds of block.

An **encoder block** is a self-attention sublayer (6.1) followed by a feed-forward sublayer (6.5), each wrapped in the residual connections and normalization of 6.3 and 6.4. Its self-attention is **bidirectional**: every token may attend to every other token, to its left and to its right, so there is no mask. A **decoder block** has the same two sublayers, but its self-attention is **causal** (6.1.4), blocking attention to later tokens. In the original translation design, a decoder block also has a third sublayer in the middle, **cross-attention**, whose queries come from the decoder and whose keys and values come from the output of an encoder. Those are the pieces; the three families are three ways of combining them.

**Encoder-only** models stack encoder blocks and nothing else. Each output vector is a contextual representation of its token, informed by the whole sentence. BERT is the standard example. **Decoder-only** models stack decoder blocks without the cross-attention sublayer, since there is no encoder to attend to. GPT and Llama are decoder-only. **Encoder-decoder** models have both stacks, joined by cross-attention. The original transformer and T5 are in this family.

In terms of the attention pattern, the three families are three masks. There is also an in-between: a **prefix** (or non-causal decoder) mask lets a prefix, such as the instruction or the document being summarized, be read in both directions, while everything after the prefix is generated left to right. Here are the patterns for five tokens (1 means "may attend", row = the token looking), with the number of attending pairs, computed by code:

```text
 bidirectional        causal              prefix (first 2 tokens)
 (encoder)            (decoder-only)      (non-causal decoder)
 1 1 1 1 1            1 0 0 0 0           1 1 0 0 0
 1 1 1 1 1            1 1 0 0 0           1 1 0 0 0
 1 1 1 1 1            1 1 1 0 0           1 1 1 0 0
 1 1 1 1 1            1 1 1 1 0           1 1 1 1 0
 1 1 1 1 1            1 1 1 1 1           1 1 1 1 1
 25 pairs             15 pairs            16 pairs
```

Each family is paired with a training objective, a way of turning raw text into practice questions (Chapter 8.1 covers them in depth). **Causal language modeling** hides nothing: at every position, the model predicts the next token. **Masked language modeling** (MLM) hides some tokens and asks the model to fill them in from both sides. **Span corruption**, used by T5, hides whole stretches of text, replaces each with a placeholder token (called a sentinel), and trains the model to output the missing stretches.

| Family | Attention | Typical objective | Strength | Typical use | Examples |
|---|---|---|---|---|---|
| Encoder-only | Bidirectional | Masked language modeling | Rich representations of existing text | Classification, retrieval, embeddings | BERT, ModernBERT |
| Decoder-only | Causal | Next-token prediction | Generation; one simple stack | Chat, writing, code, general prompting | GPT, Llama 3 |
| Encoder-decoder | Bidirectional encoder, causal decoder, cross-attention between | Span corruption or MLM | Mapping one text to another | Translation, summarization | Original transformer, T5 |

### At the whiteboard

**What the training signal looks like.** Take the sentence "the cat sat on the mat", six tokens. A causal model reads "the cat sat on the" and predicts "cat sat on the mat", so one pass yields five predictions, a signal at every position (6.1.4). A masked model with a hidden token gets a signal only where tokens were hidden. BERT masks about 15 percent of the tokens, which means that on a 100-token passage it learns from about 15 predictions, against 99 for a causal model. Devlin's own summary of the trade is that masked modeling takes slightly longer to converge because only 15 percent of the tokens are predicted, but that its results are much better almost immediately on the tasks that need two-sided context. A T5-style example hides a stretch: the input "the cat `<X>` the mat" has the target "`<X>` sat on `<Y>`", where `<X>` is the sentinel standing for the missing stretch "sat on", and `<Y>` marks the end.

**The encoder-decoder, drawn out.** In the original design, the encoder reads the whole source once, producing one contextual vector per source token. The decoder then runs autoregressively, and in every decoder block the cross-attention sublayer lets it look at all of those vectors.

```text
 source tokens                          target tokens (shifted right)
      |                                          |
 [ encoder block ] x N                  [ decoder block ] x N
   bidirectional self-attn                 causal self-attn
   feed-forward                            cross-attention  <----+
      |                                    feed-forward          |
      '--- encoder output (keys, values) ----------------------- '
                                                 |
                                          next-token scores
```

**Choosing for the three teams.** The spam classifier reads a complete message and outputs one label, so a bidirectional encoder is a natural fit. BERT prepends a special `[CLS]` token whose output vector is fed to a small classification layer. The chatbot must produce open-ended text one token at a time, which is what a causal decoder does, and its single stack serves for both reading the prompt and writing the reply. The translator maps one sequence to another of different length, the problem 4.10 introduced, which an encoder-decoder was built for. Many modern systems blur these lines, as the evidence below shows.

**What the evidence says about the trade-offs.** In 2022 the BigScience team (Wang and colleagues) ran a controlled comparison, with models of 5 billion parameters (11 billion for the encoder-decoder) trained on 168 billion tokens. They tested causal and non-causal decoder-only models and an encoder-decoder, trained with autoregressive and masked objectives, with and without a final round of multitask finetuning on many prompted tasks. Two findings stand out. Without multitask finetuning, the causal decoder trained on the standard next-token objective had the best zero-shot generalization. With multitask finetuning, the encoder-decoder pretrained with masked language modeling performed best. They also showed that a causal decoder could be converted into a performant non-causal decoder by a short masked-language-modeling adaptation. So no family dominates in every setting, and what each does well depends on how the model is trained afterward. This is a single study at one scale, but it is the cleanest comparison available.

In practice, most of the general-purpose chat models named in this book, Llama 3 among them (5.2, 6.5), are decoder-only. A single stack with a single kind of block, one simple objective that uses every token as a training example, and the ability to be steered by a prompt without task-specific heads have been enough to carry the approach, and it pairs naturally with the key-value cache of Chapter 10.2.

**The encoders are not finished.** One might expect encoder-only models to have faded. A December 2024 paper from Answer.AI and collaborators argues otherwise: encoder-only models, in its words, offer a great performance-size trade-off for retrieval and classification relative to larger decoder-only models, and remain widely used in non-generative applications. Their ModernBERT brought the improvements of this chapter to the family: rotary positions instead of absolute ones (6.2), a gated feed-forward layer (6.5), most bias terms removed, attention that alternates between global layers (every third layer) and local sliding-window layers of 128 tokens, and a native sequence length of 8,192 tokens against the 512 of the original BERT. It was trained on 2 trillion tokens of text and code, and comes in a 149-million-parameter base size (22 layers) and a 395-million-parameter large size (28 layers). The authors report state-of-the-art results among encoders on classification and on retrieval, and processing 8,192-token sequences nearly twice as fast as earlier encoders. Encoders like this sit at the heart of the embedding models (Chapter 20) and rerankers (Chapter 22.6) that Part IV builds on.

The difference between an encoder block and a decoder-only block is small enough to write as a single module with a switch:

```python
# Untested (PyTorch is not installed in my sandbox). One block; the only difference
# between an encoder-style and a decoder-only-style block is the 'causal' flag.
import torch.nn.functional as F
from torch import nn

class Block(nn.Module):
    def __init__(self, d, n_heads, d_ff, causal):
        super().__init__()
        self.h, self.causal = n_heads, causal
        self.n1, self.n2 = nn.LayerNorm(d), nn.LayerNorm(d)
        self.qkv, self.proj = nn.Linear(d, 3 * d, bias=False), nn.Linear(d, d, bias=False)
        self.mlp = nn.Sequential(nn.Linear(d, d_ff), nn.GELU(), nn.Linear(d_ff, d))

    def forward(self, x):                                       # x: (batch, T, d)
        B, T, d = x.shape
        q, k, v = self.qkv(self.n1(x)).chunk(3, dim=-1)
        q, k, v = (t.view(B, T, self.h, d // self.h).transpose(1, 2) for t in (q, k, v))
        a = F.scaled_dot_product_attention(q, k, v, is_causal=self.causal)  # False: bidirectional
        x = x + self.proj(a.transpose(1, 2).reshape(B, T, d))   # residual, as in 6.3
        return x + self.mlp(self.n2(x))
```

Five misconceptions to clear away. "Decoder" in decoder-only does not mean the model has an encoder somewhere: it means only the causal-attention kind of block, with no cross-attention. BERT is not unable to produce text in principle; it is trained to fill blanks using both sides, which does not give it a natural left-to-right way to write, so it is not used as a chatbot. Bidirectional is not automatically "better understanding": it helps when the whole input is available and must be summarized into a decision, and it is not usable for next-token generation without changes. A decoder-only model can classify, by being prompted or finetuned to output the label as text, so the families overlap more than the names suggest. And an encoder is not obsolete because decoders are bigger; for cheap, fast representations of existing text it is often the better tool.

With the parts and the three ways of arranging them in hand, there is nothing left to introduce. What is left is to put them together in code, building and training a small decoder-only language model, which is the last section of the chapter.

---

## 6.7 Implementing a transformer language model in PyTorch

### The vocabulary

Here is the most dangerous bug in this whole chapter, and it does not announce itself. A team writes its first transformer language model and gets the causal mask (6.1.4) slightly wrong, so each position can see the token it is supposed to predict. Training starts, and the loss plunges toward zero faster than anyone expected. Everyone celebrates for about an hour, until the first sample is generated and comes out as gibberish. The model never learned language. It learned to read the answer off the page.

That is a specific case of a general fact. In Andrej Karpathy's well-known essay on training neural networks, the two observations that motivate everything else are that the convenient libraries do not remove the need to understand what is underneath, and that mistakes are usually silent: a misconfigured network will raise an exception only if you are lucky, and most of the time it simply trains and works a bit worse. Building a model is therefore half writing code and half proving that the code means what you think. This section does both: it assembles the parts of the chapter into a complete decoder-only language model, and then it runs the model through the checks that catch silent failures.

Some terms first. A **language model** here means a decoder-only transformer (6.6) trained to predict the next token. Its **configuration** is the handful of numbers that fix its shape: the vocabulary size *V* (5.2), the model width *d*, the number of layers *L*, the number of attention heads *h*, the feed-forward hidden width *d*ff (6.5), and the **context length** *T*, the longest sequence it can process (6.2). A training batch is a pair of integer grids of shape (*B*, *T*): the **inputs**, and the **targets**, which are the same tokens shifted one place left, so that the target at each position is the next token. The model outputs **logits** of shape (*B*, *T*, *V*), and the **loss** is the cross-entropy (3.5) between each position's softmax and its target, averaged over all positions. **Perplexity** is *e* raised to the loss, a more intuitive reading: a model whose loss is 3.12 is, on average, as unsure as if it were choosing among about 23 equally likely tokens at each step.

### At the whiteboard

**The whole model in one picture.** Every box below is something you have already met:

```text
 token IDs (B, T)
   |  embedding lookup (V x d)  +  position information (T x d)   5.3, 6.2
   v
 x (B, T, d)
   |  repeat L times:
   |     x = x + attention(norm(x))      causal, h heads          6.1, 6.3, 6.4
   |     x = x + mlp(norm(x))            up, activation, down     6.5
   v
 norm                                                              6.4
   |  multiply by the transposed embedding table (tied)          5.3
   v
 logits (B, T, V)  ->  cross-entropy against targets (the IDs shifted by one)
```

**The parameter count, from the formula.** With biases left out and the embedding table shared between input and output, the total is *V* × *d* (token table) + *T* × *d* (position table) + *L* × (4*d*² for attention + 2 × *d* × *d*ff for the MLP + 2*d* for two norms) + *d* (the final norm). For the toy model I built below (*V* = 21, *T* = 32, *d* = 32, *L* = 2, *d*ff = 128), this gives 26,432 parameters, and counting the arrays in the code gives exactly the same number. As a scale check, plugging in the shape of GPT-2 small (*V* = 50,257, *T* = 1,024, *d* = 768, *L* = 12, *d*ff = 3,072) gives about 124.3 million, in line with the "124M" in the model's name once you ignore its bias terms.

**A working model, with its own autograd.** PyTorch is not installed in my sandbox, so to be able to run and check the whole design I wrote the model twice: once in plain NumPy on top of a small reverse-mode autograd (the same algorithm as 4.3 and 4.7, now vectorized), and once in PyTorch for you to use. The NumPy version is the one I ran. It is a complete two-layer transformer with the pieces of this chapter: learned position vectors, pre-norm RMSNorm blocks, causal multi-head attention, a ReLU feed-forward layer, residual connections, the 1/√(2*L*) scaling of residual-branch outputs from 4.4 and 6.3, and a tied output layer. The full script, `[mini_gpt_numpy.py](./code/mini_gpt_numpy.py)`, is the companion file to this section. Its forward pass is only this long:

```python
# Tested: this method is from mini_gpt_numpy.py, which ran end to end (NumPy only)
def forward(s, idx):                         # idx: (B, T) integer token IDs -> logits (B, T, V)
    B, Tn = idx.shape; d, h = s.d, s.h; dk = d // h
    x = s.E.rows(idx) + s.P.rows(np.arange(Tn))              # token + position vectors
    mask = T(np.triu(np.full((Tn, Tn), -1e9), 1))            # -inf above the diagonal: causal
    for b in s.blocks:
        z = s.rms(x, b['g1'])                                # pre-norm (6.4)
        sp = lambda W: z.matmul(W).reshape(B, Tn, h, dk).transpose((0, 2, 1, 3))
        q, k, v = sp(b['Wq']), sp(b['Wk']), sp(b['Wv'])
        sc = q.matmul(k.transpose((0, 1, 3, 2))) * (1.0 / np.sqrt(dk)) + mask   # scaled scores (6.1.2)
        e = (sc - T(sc.data.max(-1, keepdims=True))).exp()
        p = e * (e.sum(axis=-1, keepdims=True)) ** -1                           # softmax
        y = p.matmul(v).transpose((0, 2, 1, 3)).reshape(B, Tn, d).matmul(b['Wo'])
        x = x + y                                                               # residual (6.3)
        x = x + s.rms(x, b['g2']).matmul(b['W1']).relu().matmul(b['W2'])        # MLP (6.5)
    x = s.rms(x, s.gf)
    return x.matmul(s.E.transpose((1, 0)))                                      # tied output matrix
```

**The checks, following the spirit of Karpathy's recipe, and what they showed.** The corpus is deliberately tiny: six simple sentences ("the cat sat on the mat.", "a fish swam in the lake." and so on) chained in random order into 9,632 characters, with each character as a token, so *V* = 21.

1. **Verify the loss at initialization.** A freshly initialized model that knows nothing should assign roughly equal probability to every token, so its loss should be about ln *V*. Here ln 21 = 3.045, and the model's first loss was 3.077. If it had been 8 or 0.5, something would be wrong in the output layer or the initialization (4.4). For a GPT-2-sized vocabulary the target would be ln 50,257 = 10.82.
2. **Check causality directly.** I changed the token at position 20 of a batch and compared the logits. The logits at positions 0 to 19 were identical, and the logits at position 20 changed. This is the test that would have caught the opening bug before it cost an hour.
3. **Check the gradients.** Each parameter's gradient from the backward pass was compared with a numerical gradient (nudging the weight by a millionth and measuring the change in loss, as in 4.3). On four sampled weights the relative errors were 4 × 10⁻⁵, 8 × 10⁻⁸, 2 × 10⁻⁸ and 2 × 10⁻⁷. The backward pass computes what it claims to.
4. **Overfit one batch.** Train on a single fixed batch and the loss should go to nearly zero, because a model with enough capacity can memorize it. If it cannot, the code has a bug or the model is too small. Here the loss went from 3.069 to 0.279 at step 49 and 0.028 at step 149.
5. **Then train for real.** With 16 random windows of 32 characters per step and the Adam optimizer, the training loss fell from 3.077 to 0.633 at step 100, 0.206 at step 300 and 0.139 at step 600, while the loss on held-out text (3.2) fell from 2.921 to 0.154. The whole run took 8 seconds on a CPU. A sample generated from the trained model began: *"the log. the dog ran to the park. the dog sat on the log. a bird sang in the treee. the cat saw the dog."* Mostly fluent, with one misspelling that shows the model is not finished.

A caution on reading those numbers. The corpus is six sentences, so a loss of 0.15 reflects an extremely easy dataset (perplexity about 1.17) and says nothing about what the same architecture would score on real text. The point of the run is to validate the machinery, and the checks above are what let you trust it.

**The same model in PyTorch.** This is the version for real use. It follows the same structure and uses the library's fused attention function (6.1) and AdamW with warmup, cosine decay and gradient clipping (4.7):

```python
# Untested (PyTorch is not installed in my sandbox); it mirrors the NumPy model that was run above.
import math, torch
import torch.nn as nn
import torch.nn.functional as F

class RMSNorm(nn.Module):
    def __init__(s, d, eps=1e-6):
        super().__init__(); s.w, s.eps = nn.Parameter(torch.ones(d)), eps
    def forward(s, x):
        xf = x.float(); xf = xf * torch.rsqrt(xf.pow(2).mean(-1, keepdim=True) + s.eps)
        return (xf * s.w).type_as(x)

class Attention(nn.Module):
    def __init__(s, d, h):
        super().__init__(); s.h = h
        s.qkv, s.o = nn.Linear(d, 3 * d, bias=False), nn.Linear(d, d, bias=False)
    def forward(s, x):
        B, T, d = x.shape
        q, k, v = s.qkv(x).split(d, dim=2)
        q, k, v = (t.view(B, T, s.h, d // s.h).transpose(1, 2) for t in (q, k, v))
        y = F.scaled_dot_product_attention(q, k, v, is_causal=True)      # causal mask built in
        return s.o(y.transpose(1, 2).reshape(B, T, d))

class MLP(nn.Module):
    def __init__(s, d, dff):
        super().__init__(); s.up, s.down = nn.Linear(d, dff, bias=False), nn.Linear(dff, d, bias=False)
    def forward(s, x): return s.down(F.gelu(s.up(x)))

class Block(nn.Module):
    def __init__(s, d, h, dff):
        super().__init__()
        s.n1, s.attn, s.n2, s.mlp = RMSNorm(d), Attention(d, h), RMSNorm(d), MLP(d, dff)
    def forward(s, x):
        x = x + s.attn(s.n1(x))
        return x + s.mlp(s.n2(x))

class GPT(nn.Module):
    def __init__(s, V, T_max, d=384, h=6, L=6):
        super().__init__(); s.T_max = T_max
        s.tok, s.pos = nn.Embedding(V, d), nn.Embedding(T_max, d)
        s.blocks = nn.ModuleList(Block(d, h, 4 * d) for _ in range(L))
        s.norm, s.head = RMSNorm(d), nn.Linear(d, V, bias=False)
        s.head.weight = s.tok.weight                                      # weight tying (5.3)
        for m in s.modules():
            if isinstance(m, (nn.Linear, nn.Embedding)): nn.init.normal_(m.weight, 0.0, 0.02)
        for name, p in s.named_parameters():                              # scale residual outputs (4.4, 6.3)
            if name.endswith("o.weight") or name.endswith("down.weight"):
                nn.init.normal_(p, 0.0, 0.02 / math.sqrt(2 * L))

    def forward(s, idx, targets=None):
        B, T = idx.shape
        x = s.tok(idx) + s.pos(torch.arange(T, device=idx.device))
        for b in s.blocks: x = b(x)
        logits = s.head(s.norm(x))                                        # (B, T, V)
        loss = None if targets is None else F.cross_entropy(logits.view(-1, logits.size(-1)), targets.view(-1))
        return logits, loss

    @torch.no_grad()
    def generate(s, idx, n, temperature=1.0, top_k=None):
        for _ in range(n):
            logits, _ = s(idx[:, -s.T_max:])
            logits = logits[:, -1, :] / temperature
            if top_k is not None:
                v, _ = torch.topk(logits, top_k); logits[logits < v[:, [-1]]] = -float("inf")
            idx = torch.cat([idx, torch.multinomial(F.softmax(logits, dim=-1), 1)], dim=1)
        return idx

# Training loop skeleton: x, y = get_batch() returns (B, T) int64 tensors, y is x shifted by one
def get_lr(step, warmup=100, max_steps=5000, lr_max=1e-3, lr_min=1e-4):
    if step < warmup: return lr_max * (step + 1) / warmup
    t = (step - warmup) / (max_steps - warmup)
    return lr_min + 0.5 * (lr_max - lr_min) * (1 + math.cos(math.pi * t))

model = GPT(V=65, T_max=256).to(device)
decay = [p for p in model.parameters() if p.dim() >= 2]; no_decay = [p for p in model.parameters() if p.dim() < 2]
opt = torch.optim.AdamW([{"params": decay, "weight_decay": 0.1}, {"params": no_decay, "weight_decay": 0.0}],
                        lr=1e-3, betas=(0.9, 0.95))
for step in range(5000):
    for g in opt.param_groups: g["lr"] = get_lr(step)
    x, y = get_batch("train")
    _, loss = model(x.to(device), y.to(device))
    opt.zero_grad(set_to_none=True); loss.backward()
    torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
    opt.step()
```

A few details in that code repay a second look. The tied weights are the same tensor, so it is counted once. Weight decay (3.7) is applied only to matrices, not to the one-dimensional gain vectors of the norms, which is a common convention. In `generate`, the whole context is run through the model for every new token, which is simple but wasteful: each step recomputes keys and values that have not changed, and the KV cache of Chapter 10.2 exists to remove that waste. The decoding choices, temperature and top-*k* (keeping only the *k* most likely tokens), are the subject of Chapter 10.1.

### How it looks at real scale, and what goes wrong silently

For a sense of scale, Karpathy's nanoGPT project is the best-known compact reference. Its README describes a character-level Shakespeare model with a context of 256 characters, 384 feature channels and a 6-layer transformer with 6 heads per layer, which trains in about 3 minutes on one A100 GPU to a best validation loss of 1.4697 (perplexity about 4.35). A smaller variant for a CPU (4 layers, 4 heads, width 128, context of 64) reaches about 1.88. The repository's headline run reproduces GPT-2 (124M) on OpenWebText in about 4 days on a node of eight A100 GPUs, to a loss near 2.85. The original GPT-2 checkpoint scores about 3.12 on that data (perplexity about 23), and the gap to 2.85 is attributed to the difference between OpenWebText and GPT-2's closed training set. The repository's model file and training loop are each about 300 lines, which is the main lesson of this section: the architecture is small, and the difficulty is in the data, the compute and the care. The README now points to a newer project, nanochat, and describes nanoGPT as deprecated since November 2025, so check the current repositories before you copy anything.

The silent failures are the ones that cost days, so it helps to keep the symptoms next to their usual causes:

| Symptom | Likely cause | Check |
|---|---|---|
| Initial loss far from ln V | Bad output-layer scale or initialization | Print the loss before any update (4.4) |
| Loss plunges to nearly zero at once, but samples are gibberish | Information leak: the causal mask or the target shift is wrong | The causality test above; print one input and target pair |
| Loss stays at ln V and never moves | Gradients not flowing, learning rate far too small, or the graph detached | Overfit one batch |
| NaN or infinity | Learning rate too high, or half-precision overflow in the norm (6.4) | Clip gradients; compute norms in 32-bit |
| Training loss low, validation loss high | Overfitting | 3.6 and 3.7 |
| Validation results differ between runs of the same input | The model was left in training mode, so dropout is active | `model.eval()` (4.7) |

Four misconceptions to clear away. A language model is not a large body of code: the implementation above is under a hundred lines, and the hard parts are the data and compute behind it (Chapter 8). A falling loss is not proof of correctness, as the opening bug shows. A low loss on a toy corpus says nothing about general ability. And a model that trains is not necessarily a model that is right, which is why the checks come before the long run.

**Takeaway.** A transformer language model is a short list of parts you now know by name: a token table plus positions, a stack of blocks that each let tokens look at their predecessors through attention and then think about themselves in a feed-forward layer, all of it added into a residual stream and kept in range by normalization, and a tied output matrix that turns the final vector into next-token probabilities. Because training fails silently, a model is only as trustworthy as the checks run on it: loss at initialization, a causality test, a gradient check and an overfit-one-batch run cost minutes and catch the bugs that otherwise cost weeks. With the architecture in hand, Chapter 7 looks at how modern models change these parts for speed, length and scale: BERT, GPT and T5 families, grouped-query attention, FlashAttention, mixtures of experts, state-space models and long-context techniques.

---

## Sources

### Sources for 6.1

1. Vaswani, A., et al. "Attention Is All You Need." NeurIPS 2017. https://arxiv.org/abs/1706.03762 (scaled dot-product and multi-head attention; the reason for the 1/sqrt(d_k) scaling; masking in the decoder; 28.4 BLEU on WMT 2014 English-German; 3.5 days on eight GPUs for English-French; twelve hours for the base model on eight P100 GPUs; contribution notes; complexity comparison with recurrent layers)
2. Michel, P., Levy, O., and Neubig, G. "Are Sixteen Heads Really Better than One?" NeurIPS 2019. https://arxiv.org/abs/1905.10650 (most attention heads can be removed at test time without significant loss; 8 of 96 heads in the translation model; encoder-decoder attention more sensitive)
3. Bahdanau, D., Cho, K., and Bengio, Y. "Neural Machine Translation by Jointly Learning to Align and Translate." 2014. https://arxiv.org/abs/1409.0473 (additive attention in an encoder-decoder; the origin of attention for translation)

### Sources for 6.2

1. Vaswani, A., et al. "Attention Is All You Need." NeurIPS 2017. https://arxiv.org/abs/1706.03762 (sinusoidal positional encodings; learned embeddings giving nearly identical results; the extrapolation hypothesis)
2. Su, J., et al. "RoFormer: Enhanced Transformer with Rotary Position Embedding." 2021. https://arxiv.org/abs/2104.09864 (rotating queries and keys; absolute position by rotation with explicit relative dependence)
3. Press, O., Smith, N. A., and Lewis, M. "Train Short, Test Long: Attention with Linear Biases Enables Input Length Extrapolation." ICLR 2022. https://arxiv.org/abs/2108.12409 (ALiBi; sinusoidal extrapolates only a few dozen tokens; learned embeddings cannot encode positions beyond L; 1.3B model trained at 1,024 matching sinusoidal trained at 2,048 with 11 percent faster training and 11 percent less memory)
4. Llama Team, AI @ Meta. "The Llama 3 Herd of Models." 2024. https://arxiv.org/abs/2407.21783 (RoPE base frequency of 500,000; 8K pre-training window extended to 128K in six stages because attention compute grows quadratically); and Le Scao, T., et al. "What Language Model to Train if You Have One Million GPU Hours?" 2022. https://arxiv.org/abs/2210.15424 (comparison of learned, rotary, ALiBi and no position embeddings; learned embeddings popular in LLMs)

### Sources for 6.3

1. Elhage, N., et al. "A Mathematical Framework for Transformer Circuits." Transformer Circuits Thread, 2021. https://transformer-circuits.pub/2021/framework (the residual stream; layers read by linear projection and write by addition; analysis limited to small attention-only models; MLP layers harder to understand)
2. Veit, A., Wilber, M., and Belongie, S. "Residual Networks Behave Like Ensembles of Relatively Shallow Networks." NeurIPS 2016. https://arxiv.org/abs/1605.06431 (exponentially many paths; removing single layers does not noticeably affect performance; effective paths are short)
3. Zhu, D., et al. "Hyper-Connections." 2024. https://arxiv.org/abs/2409.19606 (an alternative to residual connections with learnable depth and width connections; pretraining improvements on dense and sparse language models)
4. Peng, W., et al. "Ablate and Rescue: A Causal Analysis of Residual Stream Hyper-Connections." 2026. https://arxiv.org/abs/2603.14833 (describes manifold-constrained hyper-connections; notes that interpretability tools assume a single residual stream)

### Sources for 6.4

1. Zhang, B. and Sennrich, R. "Root Mean Square Layer Normalization." NeurIPS 2019. https://arxiv.org/abs/1910.07467 (re-centering invariance hypothesized dispensable; comparable performance; 7 to 64 percent less running time)
2. Sun, W., Song, X., Li, P., Yin, L., Zheng, Y., and Liu, S. "The Curse of Depth in Large Language Models." 2025. https://arxiv.org/abs/2502.05795 (Pre-LN output variance grows with depth; deep layers contribute little; layer-pruning results on open models; LayerNorm Scaling); together with "Bounded Hyperbolic Tangent: A Stable and Efficient Alternative to Pre-Layer Normalization in Large Language Models," arXiv:2601.09719 (2026), which summarizes LayerNorm Scaling, RMSNorm and Peri-LN, and the cost of doubling normalization
3. Dehghani, M., et al. "Scaling Vision Transformers to 22 Billion Parameters." ICML 2023. https://arxiv.org/abs/2302.05442 (divergence near 8B parameters from extreme attention logits; QK normalization; omitting biases for about 3 percent higher utilization)
4. Mukherjee, I. "QK norm," explainer quoting the Gemma 3 and Qwen 3 technical reports. https://ishanjmukherjee.github.io/qk-norm (Gemma 3 replacing soft-capping with QK-norm; Qwen 3 introducing QK-Norm; RMSNorm as the usual choice); and Raschka, S., "QK-Norm," LLM Architecture Gallery (applied before RoPE)

### Sources for 6.5

1. Geva, M., Schuster, R., Berant, J., and Levy, O. "Transformer Feed-Forward Layers Are Key-Value Memories." EMNLP 2021. https://arxiv.org/abs/2012.14913 (two-thirds of the parameters; keys as pattern detectors; values as output-vocabulary distributions; output built up across layers through residual connections)
2. Meng, K., Bau, D., Andonian, A., and Belinkov, Y. "Locating and Editing Factual Associations in GPT." NeurIPS 2022. https://arxiv.org/abs/2202.05262 (causal tracing; mid-layer feed-forward modules; Rank-One Model Editing)
3. Niu, J., Liu, A., Zhu, Z., and Penn, G. "What does the Knowledge Neuron Thesis Have to do with Knowledge?" ICLR 2024. https://arxiv.org/abs/2405.02421 (the knowledge-storage thesis as an oversimplification; token expression patterns); and the related-work summary in "Summing Up the Facts: Additive Mechanisms Behind Factual Recall in LLMs," https://arxiv.org/abs/2402.07321 (editing success at a layer not a reliable localization signal)
4. Hugging Face model configuration for Meta-Llama-3-8B. (hidden_size 4096, intermediate_size 14336, 32 layers, 32 attention heads, 8 key-value heads, no biases, untied embeddings, vocab_size 128256, activation silu); for the original transformer's dimensions see the sources for 6.1

### Sources for 6.6

1. Devlin, J., Chang, M.-W., Lee, K., and Toutanova, K. "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding." NAACL 2019. https://arxiv.org/abs/1810.04805 (bidirectional encoder; masked language modeling of about 15 percent of tokens; the [CLS] token); see also Devlin's CS224N lecture slides, https://web.stanford.edu/class/archive/cs/cs224n/cs224n.1204/slides/Jacob_Devlin_BERT.pdf (masked LM predicts 15 percent of tokens and converges slightly slower)
2. Raffel, C., et al. "Exploring the Limits of Transfer Learning with a Unified Text-to-Text Transformer." JMLR 2020. https://arxiv.org/abs/1910.10683 (the T5 encoder-decoder; text-to-text framing; span corruption)
3. Wang, T., Roberts, A., Hesslow, D., Le Scao, T., Chung, H. W., Beltagy, I., Launay, J., and Raffel, C. "What Language Model Architecture and Pretraining Objective Works Best for Zero-Shot Generalization?" ICML 2022. https://arxiv.org/abs/2204.05832 (the controlled comparison of architectures and objectives; 5B and 11B parameter models on 168B tokens; adaptation between architectures)
4. Warner, B., et al. "Smarter, Better, Faster, Longer: A Modern Bidirectional Encoder for Fast, Memory Efficient, and Long Context Finetuning and Inference." 2024. https://arxiv.org/abs/2412.13663 (ModernBERT: 2 trillion tokens, 8,192-token context, RoPE, GeGLU, alternating attention, 149M and 395M parameter sizes)

### Sources for 6.7

1. Karpathy, A. "A Recipe for Training Neural Networks." 2019. http://karpathy.github.io/2019/04/25/recipe/ (training fails silently; verify the loss at initialization; overfit one batch; fix the random seed)
2. Karpathy, A. nanoGPT README. https://github.com/karpathy/nanoGPT (character-level Shakespeare model: 6 layers, 6 heads, 384 channels, context 256, about 3 minutes on one A100, best validation loss 1.4697; small CPU configuration; GPT-2 124M reproduction in about 4 days on 8 A100 GPUs to a loss near 2.85; GPT-2 checkpoint at 3.12 on OpenWebText; train.py and model.py of about 300 lines each; deprecated in November 2025 in favour of nanochat)
3. Radford, A., et al. "Language Models are Unsupervised Multitask Learners." OpenAI, 2019. (the GPT-2 family; the model shape used for the parameter-count check)
4. Companion code for this section: mini_gpt_numpy.py (NumPy-only tiny transformer with its own autograd; the checks and training run reported above were produced by it)

Verified on: 2026-12-12
