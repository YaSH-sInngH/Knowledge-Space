# Generative AI and RAG

# Table of Contents: (Basic to Advanced)

## PART I: Prerequisites

### Chapter 1: Python and Engineering Basics

- 1.1 Python syntax, data types, control flow
- 1.2 Functions, classes, modules
- 1.3 Virtual environments and package management
- 1.4 NumPy: arrays, broadcasting, vectorized operations
- 1.5 pandas: DataFrames, cleaning, joins
- 1.6 Jupyter notebooks
- 1.7 Git and version control
- 1.8 HTTP, REST APIs, JSON
- 1.9 Async programming basics

### Chapter 2: Mathematics for Generative AI

- 2.1 Linear algebra
    - 2.1.1 Scalars, vectors, matrices, tensors
    - 2.1.2 Dot product and matrix multiplication
    - 2.1.3 Norms
    - 2.1.4 Cosine similarity
    - 2.1.5 Eigenvalues, eigenvectors, SVD
- 2.2 Calculus
    - 2.2.1 Derivatives and partial derivatives
    - 2.2.2 Gradients
    - 2.2.3 Chain rule
- 2.3 Probability and statistics
    - 2.3.1 Random variables and distributions
    - 2.3.2 Expectation and variance
    - 2.3.3 Conditional probability and Bayes' rule
    - 2.3.4 Joint and marginal distributions
    - 2.3.5 Entropy and cross-entropy
    - 2.3.6 KL divergence
    - 2.3.7 Maximum likelihood estimation
- 2.4 Optimization
    - 2.4.1 Gradient descent
    - 2.4.2 Stochastic and mini-batch gradient descent
    - 2.4.3 Learning rate and schedules
    - 2.4.4 Adam

### Chapter 3: Machine Learning Fundamentals

- [3.1 Supervised vs unsupervised learning](p2c3.1-supervised-vs-unsupervised-learning.md)
- [3.2 Train, validation, and test splits](p2c3.2-train-validation-and-test-splits.md)
- [3.3 Linear regression](p2c3.3-linear-regression.md)
- [3.4 Logistic regression](p2c3.4-logistic-regression.md)
- [3.5 Loss functions](p2c3.5-loss-function.md)
- [3.6 Overfitting, underfitting, bias-variance](https://)
- [3.7 Regularization](https://)
- [3.8 Evaluation metrics (accuracy, precision, recall, F1)](https://)

### Chapter 4: Deep Learning Fundamentals

- [4.1 Perceptron and multilayer perceptron](./QA-Deep-Learning-Fundamentals.md#41-perceptron-and-multilayer-perceptron)
- [4.2 Activation functions](./QA-Deep-Learning-Fundamentals.md#42-activation-functions)
- [4.3 Forward pass and backpropagation](./QA-Deep-Learning-Fundamentals.md#43-forward-pass-and-backpropagation)
- [4.4 Weight initialization](./QA-Deep-Learning-Fundamentals.md#44-weight-initialization)
- [4.5 Normalization (batch norm, layer norm)](./QA-Deep-Learning-Fundamentals.md#45-normalization-batch-norm-layer-norm)
- [4.6 Dropout](./QA-Deep-Learning-Fundamentals.md#46-dropout)
- [4.7 PyTorch: tensors, autograd, `nn.Module`, training loop](./QA-Deep-Learning-Fundamentals.md#47-pytorch-tensors-autograd-nnmodule-training-loop)
- [4.8 Convolutional neural networks](./QA-Deep-Learning-Fundamentals.md#48-convolutional-neural-networks)
- [4.9 RNN, LSTM, GRU](./QA-Deep-Learning-Fundamentals.md#49-rnn-lstm-gru)
- [4.10 Sequence-to-sequence models](./QA-Deep-Learning-Fundamentals.md#410-sequence-to-sequence-models)
- [4.11 Word embeddings (word2vec, GloVe)](./QA-Deep-Learning-Fundamentals.md#411-word-embeddings-word2vec-glove)

## PART II: Transformers and Large Language Models

### Chapter 5: Text Representation

- [5.1 Tokenization](./QA-Text-Representation.md#)
    - [5.1.1 Byte-Pair Encoding (BPE)](./QA-Text-Representation.md#511-byte-pair-encoding-bpe)
    - [5.1.2 WordPiece](./QA-Text-Representation.md#512-wordpiece)
    - [5.1.3 Unigram / SentencePiece](./QA-Text-Representation.md#513-unigram-and-sentencepiece)
- [5.2 Vocabulary and special tokens](./QA-Text-Representation.md#52-vocabulary-and-special-tokens)
- [5.3 Token embeddings](./QA-Text-Representation.md#53-token-embeddings)

### Chapter 6: The Transformer Architecture

- [6.1 Attention mechanism](./c6-QA-Transformer-Architecture.md#61-attention-mechanism)
    - [6.1.1 Self-attention](./c6-QA-Transformer-Architecture.md#611-self-attention)
    - [6.1.2 Scaled dot-product attention](./c6-QA-Transformer-Architecture.md#612-scaled-dot-product-attention)
    - [6.1.3 Multi-head attention](./c6-QA-Transformer-Architecture.md#613-multi-head-attention)
    - [6.1.4 Causal masking](./c6-QA-Transformer-Architecture.md#614-causal-masking)
- [6.2 Positional information (sinusoidal, learned, RoPE, ALiBi)](./c6-QA-Transformer-Architecture.md#62-positional-information)
- [6.3 Residual connections](./c6-QA-Transformer-Architecture.md#63-residual-connections)
- [6.4 Layer normalization (LayerNorm, RMSNorm)](./c6-QA-Transformer-Architecture.md#64-layer-normalization-layernorm-rmsnorm)
- [6.5 Feed-forward layers](./c6-QA-Transformer-Architecture.md#65-feed-forward-layers)
- [6.6 Encoder-only, decoder-only, encoder-decoder variants](./c6-QA-Transformer-Architecture.md#66-encoder-only-decoder-only-and-encoder-decoder-variants)
- [6.7 Implementing a transformer language model in PyTorch](./c6-QA-Transformer-Architecture.md#67-implementing-a-transformer-language-model-in-pytorch)

### Chapter 7: Modern LLM Architectures

- 7.1 BERT, GPT, T5 families
- 7.2 Attention variants (multi-query, grouped-query, sliding window)
- 7.3 FlashAttention
- 7.4 Mixture of Experts (MoE)
- 7.5 State-space and hybrid models
- 7.6 Long-context techniques

### Chapter 8: Pretraining

- 8.1 Objectives (causal LM, masked LM)
- 8.2 Pretraining data
- 8.3 Scaling laws
- 8.4 Distributed training
- 8.5 Mixed precision

### Chapter 9: Adapting Pretrained Models (Post-Training)

- 9.1 Supervised fine-tuning and instruction tuning
- 9.2 Parameter-efficient fine-tuning (LoRA, QLoRA, adapters)
- 9.3 RLHF
- 9.4 Direct Preference Optimization (DPO)
- 9.5 Reasoning models

### Chapter 10: Inference and Serving

- 10.1 Decoding strategies (greedy, beam, temperature, top-k, top-p)
- 10.2 KV cache
- 10.3 Quantization
- 10.4 Speculative decoding
- 10.5 Serving systems

### Chapter 11: Using LLMs

- 11.1 LLM APIs and parameters
- 11.2 Prompting techniques
    - 11.2.1 Zero-shot and few-shot
    - 11.2.2 Chain-of-thought
    - 11.2.3 System prompts
    - 11.2.4 ReAct
- 11.3 Structured outputs
- 11.4 Function / tool calling
- 11.5 Streaming
- 11.6 Context windows and token budgets

### Chapter 12: LLM Limitations, Evaluation, and Safety

- 12.1 Hallucination
- 12.2 Knowledge cutoff
- 12.3 Bias
- 12.4 Safety risks
- 12.5 Benchmarks
- 12.6 LLM-as-a-judge
- 12.7 Robustness, calibration, computational cost

## PART III: Other Generative Model Families

### Chapter 13: Generative Modeling Foundations

- 13.1 Latent-variable models
- 13.2 Autoencoders
- 13.3 Variational Autoencoders (ELBO)
- 13.4 Generative Adversarial Networks
- 13.5 Normalizing flows
- 13.6 Comparison of VAEs, GANs, diffusion, and flow matching (assumptions, trade-offs, failure modes)

### Chapter 14: Diffusion Models

- 14.1 Forward (noising) and reverse (denoising) processes
- 14.2 Score matching and score-based modeling
- 14.3 Latent diffusion
- 14.4 Diffusion transformers
- 14.5 Conditioning and guidance

### Chapter 15: Flow Matching

- 15.1 Flow matching
- 15.2 Rectified flow
- 15.3 Flow matching vs diffusion

### Chapter 16: Multimodal and Frontier Generative Systems

- 16.1 Vision transformers
- 16.2 Vision-language models
- 16.3 Audio synthesis
- 16.4 Image and video generation (efficient video generation, causal generation)
- 16.5 3D generation
- 16.6 World models and JEPA-style latent predictive architectures
- 16.7 Vision-Language-Action (VLA) models

## PART IV: RAG Foundations

### Chapter 17: RAG Concepts

- 17.1 Parametric vs non-parametric memory
- 17.2 Original RAG paper (Lewis et al., 2020)
- 17.3 Problems RAG addresses (hallucination, knowledge cutoff)
- 17.4 RAG vs fine-tuning vs long-context
- 17.5 Naive RAG pipeline: indexing → retrieval → generation

### Chapter 18: Data Ingestion

- 18.1 Document loaders
- 18.2 Parsing PDFs, HTML, tables
- 18.3 OCR
- 18.4 Cleaning and deduplication
- 18.5 Metadata extraction

### Chapter 19: Chunking

- 19.1 Fixed-size chunking and overlap
- 19.2 Recursive chunking
- 19.3 Semantic chunking
- 19.4 Sentence-window chunking
- 19.5 Parent-child / small-to-big chunking
- 19.6 Context-enriched chunking
- 19.7 Reverse HyDE chunking
- 19.8 Contextual Retrieval (Anthropic)

### Chapter 20: Embeddings and Representations

- 20.1 Dense embeddings
- 20.2 Similarity metrics (cosine, dot product, Euclidean)
- 20.3 Selecting embedding models
- 20.4 Sparse representations (BM25, SPLADE)
- 20.5 Multi-vector / late interaction (ColBERT, MaxSim)
- 20.6 Multimodal embeddings

### Chapter 21: Vector Search and Vector Databases

- 21.1 Exact vs approximate nearest neighbor search
- 21.2 HNSW indexing
- 21.3 Metadata filtering
- 21.4 Multivector storage
- 21.5 Vector databases (Qdrant, Pinecone, Weaviate, Chroma)

### Chapter 22: Retrieval Strategies

- 22.1 Dense retrieval
- 22.2 Sparse retrieval
- 22.3 Hybrid retrieval
- 22.4 Reciprocal Rank Fusion (RRF)
- 22.5 Top-k selection
- 22.6 Cross-encoder reranking
- 22.7 ColBERT-based reranking

### Chapter 23: Query Transformation

- 23.1 Query rewriting
- 23.2 Query decomposition
- 23.3 Multi-query generation and RAG Fusion
- 23.4 Query routing
- 23.5 Selective retrieval decisions (when to retrieve)

### Chapter 24: Generation Stage

- 24.1 Prompt construction with retrieved context
- 24.2 Context assembly and ordering
- 24.3 Retrieval compression
- 24.4 Citations and attribution
- 24.5 Context rot and context-stuffing failure modes

### Chapter 25: RAG Evaluation

- 25.1 Retrieval metrics (Precision@k, Recall@k, Hit Rate, MRR, NDCG)
- 25.2 Why retrieval metrics can mislead for RAG
- 25.3 RAGAS metrics
    - 25.3.1 Faithfulness
    - 25.3.2 Answer relevancy
    - 25.3.3 Context precision
    - 25.3.4 Context recall
    - 25.3.5 Context entities recall
- 25.4 Faithfulness vs correctness
- 25.5 LLM-as-judge (G-Eval)
- 25.6 ARES (trained judges, prediction-powered inference)
- 25.7 Benchmarks (BEIR, MS MARCO, TREC, KILT, NoMIRACL)
- 25.8 Synthetic evaluation datasets
- 25.9 Continuous evaluation pipeline

## PART V: Advanced RAG

### Chapter 26: Advanced and Modular RAG

- 26.1 Modular RAG
- 26.2 Hybrid retrieval + reranking + query transformation pipelines
- 26.3 Corrective RAG
- 26.4 Self-RAG (reflection tokens)
- 26.5 Active retrieval-augmented generation
- 26.6 RAPTOR (tree-organized retrieval)
- 26.7 MemoRAG (global memory)
- 26.8 Adaptive RAG (routing by query complexity)
- 26.9 Latency, accuracy, and cost trade-offs across RAG types

### Chapter 27: GraphRAG

- 27.1 Knowledge graphs
- 27.2 Entity and relation extraction
- 27.3 Community summarization
- 27.4 Microsoft GraphRAG
- 27.5 Graph indexing, retrieval, and utilization
- 27.6 Multi-hop and cross-document reasoning
- 27.7 Variants (HyperGraphRAG, NodeRAG)
- 27.8 When graphs help and when they do not
- 27.9 GraphRAG vs KBQA vs LLMs-on-graphs

### Chapter 28: Agentic RAG

- 28.1 Agent planning, acting, critiquing, memory
- 28.2 Agentic RAG patterns (iterative retrieval and others)
- 28.3 ReAct, PlanRAG
- 28.4 Reinforcement-learned search agents (Search-o1, Search-R1, RAG-R1)
- 28.5 Multi-agent RAG
- 28.6 Agentic GraphRAG
    - 28.6.1 Single-agent iterative traversal
    - 28.6.2 Self-evolving GraphRAG
    - 28.6.3 RL-trained graph walkers
    - 28.6.4 Multi-agent graph systems
    - 28.6.5 Agentic graph construction
    - 28.6.6 Persistent graph memory
    - 28.6.7 Hybrid structured–unstructured retrieval

### Chapter 29: Multimodal RAG

- 29.1 Visual document RAG (page screenshots as knowledge base)
- 29.2 ColPali
- 29.3 OCR pipelines vs vision-language retrieval
- 29.4 Multimodal knowledge graph RAG

### Chapter 30: Context Engineering, Tools, and Memory

- 30.1 Prompt engineering vs context engineering
- 30.2 Write, Select, Compress, Isolate framework
- 30.3 Agent memory (episodic vs semantic)
- 30.4 Model Context Protocol (MCP): resources, tools, prompts
- 30.5 Tool discovery and tool-bloat
- 30.6 Code-execution pattern
- 30.7 Sub-agents
- 30.8 AGENTS.md

### Chapter 31: Security and Robustness of RAG

- 31.1 Knowledge-base poisoning (PoisonedRAG)
- 31.2 Visual document RAG poisoning
- 31.3 Defenses (TrustRAG, LLM-as-judge detection)
- 31.4 Robustness to counterfactual noise
- 31.5 Inter-context conflicts
- 31.6 Credential handling outside the model context

### Chapter 32: Production and LLMOps

- 32.1 Observability and evaluation harness
- 32.2 Latency and cost per RAG architecture
- 32.3 Deployment
- 32.4 Monitoring
- 32.5 Production hardening

### Chapter 33: Frameworks and Tooling

- 33.1 LangChain
- 33.2 LangGraph
- 33.3 LlamaIndex
- 33.4 CrewAI
- 33.5 AutoGen
- 33.6 Ragas
- 33.7 Hugging Face smolagents

## PART VI: Practice

### Chapter 34: Projects

- 34.1 Naive RAG over your own documents
- 34.2 Advanced RAG (hybrid retrieval + reranking + query transformation)
- 34.3 RAG evaluation pipeline with RAGAS
- 34.4 GraphRAG over a document corpus
- 34.5 Agentic RAG with LangGraph and MCP
- 34.6 Multimodal / visual document RAG
- 34.7 Train a small transformer language model
- 34.8 Train a small diffusion model

### Chapter 35: Reading List

- 35.1 Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks
- 35.2 Retrieval-Augmented Generation for Natural Language Processing: A Survey
- 35.3 Graph Retrieval-Augmented Generation: A Survey
- 35.4 Agentic Retrieval-Augmented Generation: A Survey on Agentic RAG
- 35.5 A Survey of Agentic GraphRAG
- 35.6 ARES
- 35.7 Effective context engineering for AI agents (Anthropic)
- 35.8 Contextual Retrieval (Anthropic)