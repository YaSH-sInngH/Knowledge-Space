# Python

Learning table of contents, from basics to advanced software engineering.

## Scope and Content Depth

- **Python language:** detailed explanations, multiple runnable examples with expected results, common mistakes, and exercises. Built-in types and their methods belong here.
- **Software engineering:** detailed reasoning, practical examples, design trade-offs, testing, and examples of improving existing code.
- **Standard library:** purpose, when to use it, key capabilities, important limitations, a small example where useful, and official documentation. Avoid exhaustive API walkthroughs.
- **Third-party packages and tools:** the problem solved, typical use cases, limitations, alternatives, and official documentation. Keep installation and API examples brief.
- **Mixed chapters:** explain the underlying concept thoroughly and keep library/tool coverage concise. This includes data modeling, typing, testing, concurrency, logging, packaging, and profiling.
- **Applied domains:** high-level introductions and links to the language and engineering chapters they depend on. Framework tutorials belong outside this guide.
- **Capstones:** requirements, prerequisites, milestones, design decisions, and observable acceptance criteria. Projects using packages should apply the concepts without becoming package tutorials.

## Organization and Learning Path

This README remains the TOC. As content is written, create separate chapter Markdown files in this directory and link their titles here; do not add links to files that do not exist yet.

- Begin with [orientation](#part-0-orientation) and [Python basics](#part-1-python-basics), including environment setup and an early testing exercise.
- Continue with [intermediate Python](#part-2-intermediate-python), then [advanced Python](#part-3-advanced-python).
- Use [applied domains](#part-4-applied-domains) as optional paths and [capstones](#part-6-capstone-projects) to practice.
- Consult [version changes](#part-5-whats-new-language-evolution-by-version) and [learning resources](#part-7-learning-resources-and-practice) as references.

Primary explanations live in these chapters; other chapters should introduce only what they need and link back:

| Topic | Primary chapter |
| --- | --- |
| Names, aliasing, and shallow/deep copying | [Chapter 7](#chapter-7-data-structures-lists-and-tuples), building on Chapter 2 |
| Static typing | [Chapter 21](#chapter-21-type-hints-static-typing) |
| Environments and dependencies | [Chapter 23](#chapter-23-environments-and-dependencies) |
| Testing strategy and practice | [Chapter 25](#chapter-25-testing) |
| Choosing a concurrency model | [Chapter 30](#chapter-30-concurrency-models-overview) |
| Profiling and optimization | [Chapter 35](#chapter-35-performance-and-profiling) |
| Logging and application configuration | [Chapter 39](#chapter-39-logging-observability-and-production-practices) |
| Algorithms and complexity analysis | [Chapter 41](#chapter-41-algorithms-and-data-structures-in-python) |

## Version and Compatibility Policy

**Documentation target: Python 3.15 (reviewed December 1, 2026).** This is a writing target, not a claim that examples or third-party packages have been tested on that version.

- Label version-specific syntax and APIs with their minimum Python version, especially 3.14 and 3.15 features. Give an older-version alternative when useful.
- Keep historical changes in Chapter 49; avoid repeatedly explaining release history in teaching chapters.
- Record tested Python and dependency versions with future runnable examples. Check package compatibility before using them in projects.
- Use the [official release pages](https://www.python.org/downloads/), [version support table](https://devguide.python.org/versions/), and [What's New documents](https://docs.python.org/3/whatsnew/) for current release and support information. Avoid undated “latest patch” claims.

---

## PART 0: Orientation

### Chapter 0.1: What Python Is

- Interpreted, high-level, general-purpose, dynamically typed
- CPython vs other implementations
- Python 2 vs Python 3 (2.7 is legacy)
- Release cycle: yearly releases, bugfix phase, security-only phase, end-of-life

### Chapter 0.2: Installing and Setting Up

- Installing from python.org, OS package managers, version managers
- Installing and managing interpreters with uv
- Checking the version (`python --version`, `python3 --version`)
- Multiple Python versions side by side
- First project environment: create a local `.venv`, select its interpreter, and run a script within it
- Why project dependencies should be isolated; see [Chapter 23](#chapter-23-environments-and-dependencies) for the full workflow
- Free-threaded builds (brief orientation; optional advanced path in Chapter 34)

### Chapter 0.3: Running Python

- The interactive interpreter (REPL), including the colorized REPL
- Running scripts
- `python -m module`
- `python -c`
- Command-line options and environment variables
- Source-file encoding (UTF-8 by default in Python 3; distinct from text I/O defaults in Chapter 12); see the [source encoding reference](https://docs.python.org/3/reference/lexical_analysis.html#encoding-declarations)
- Editors and IDEs (VS Code, PyCharm, Jupyter)
- `help()` and `dir()`
- Reading the official docs

---

## PART 1: Python Basics

### Chapter 1: First Program and Syntax

- `print()`
- Comments and docstrings
- Indentation rules
- Statements, expressions, line continuation
- Identifiers and naming rules
- Keywords and soft keywords (`match` / `case`: 3.10+, `type`: 3.12+, `lazy`: 3.15+)
- PEP 8 introduction

### Chapter 2: Variables and Data Types

- Variables, assignment, multiple assignment, swapping
- Dynamic typing and `type()`
- Names vs objects, `id()`, `is` vs `==`
- Mutable vs immutable
- Aliasing: multiple names can refer to the same object
- Numbers: `int` (arbitrary precision), `float`, `complex`
- `bool`, `None`
- Type conversion and casting
- Floating-point precision issues
- `Decimal` and `Fraction` (introduction)
- Constants (convention)

### Chapter 3: Operators

- Arithmetic (`+ - * / // % **`)
- Comparison and chained comparison
- Logical (`and or not`), short-circuit evaluation
- Bitwise (`& | ^ ~ << >>`)
- Assignment and augmented assignment
- Identity (`is`) and membership (`in`)
- Walrus operator `:=`
- Operator precedence
- Truthiness and falsiness

### Chapter 4: Strings

- Creating strings: single, double, triple quotes, raw strings
- Escape sequences
- Indexing and slicing
- Immutability
- Common methods (`split join strip replace find startswith` and others)
- Formatting: `%`, `str.format()`, f-strings (including f-string syntax changes in 3.12), format spec mini-language
- Template strings (t-strings, added in 3.14)
- Unicode and encoding basics, `bytes` vs `str`

### Chapter 5: Input and Output

- `input()`
- `print()` arguments (`sep`, `end`, `file`, `flush`)
- Formatted output

### Chapter 6: Control Flow

- `if` / `elif` / `else`
- Conditional expressions (ternary)
- `while` loops
- `for` loops
- `range()`
- `break`, `continue`
- Loop `else`
- `pass`
- Nested loops
- Pitfalls when modifying a collection during iteration
- `match` / `case` structural pattern matching (added in 3.10): literal, capture, sequence, mapping, class, OR, guard, wildcard patterns

### Chapter 7: Data Structures: Lists and Tuples

- Lists: creation, indexing, slicing, methods, copying (shallow vs deep), sorting (`sort` vs `sorted`, `key`, `reverse`), stacks, and queue trade-offs (brief `collections.deque` overview)
- Tuples: immutability, packing and unpacking, extended unpacking (`first, *rest = values`), single-element tuples
- Named tuples (introduction)
- Nested structures: shared mutable elements, repeated-list pitfalls, and why an immutable tuple can contain mutable objects

### Chapter 8: Data Structures: Dictionaries, Sets, and Frozen Types

- Dictionaries: creation, access, `get`, `setdefault`, `update`, `pop`, views (`keys values items`), insertion order, merge operators `|` and `|=`
- Sets: set operations, set methods
- `frozenset`
- `frozendict` (new built-in type in 3.15)
- Hashability
- Choosing the right data structure

### Chapter 9: Comprehensions and Iteration

- List, dict, and set comprehensions
- Generator expressions
- Nested comprehensions and conditionals
- Unpacking inside comprehensions (new in 3.15)
- `enumerate`, `zip`, `reversed`, `sorted`
- Iterables vs iterators
- `any`, `all`, `sum`, `min`, `max`, `map`, `filter`

### Chapter 10: Functions

- Defining and calling functions
- Parameters vs arguments
- Argument passing: object sharing, mutation vs rebinding, and effects visible to the caller
- Default values (and the mutable default pitfall)
- Keyword arguments
- Positional-only (`/`) and keyword-only (`*`) parameters
- `*args` and `**kwargs`; unpacking positional and keyword arguments at call sites
- Return values and multiple returns
- Docstrings
- Scope: LEGB, `global`, `nonlocal`
- Lambda functions
- First-class functions
- Recursion and recursion limit
- Annotations (introduction)
- First testing exercise: check a pure function's expected result, boundary inputs, and an expected failure; briefly introduce a test runner (full treatment in [Chapter 25](#chapter-25-testing))

### Chapter 11: Modules and Packages

- `import` forms (`import x`, `from x import y`, `as`)
- Module search path (`sys.path`)
- `if __name__ == "__main__":`
- Writing your own modules
- Packages and `__init__.py`
- Relative vs absolute imports
- Import-time execution and side effects, module caching, circular imports, and standard-library name shadowing
- Namespace packages
- Lazy imports (`lazy import`, PEP 810, new in 3.15)
- Standard library overview (`dir()`, `help()`)

### Chapter 12: File Handling

- `open()` and modes
- Text vs binary
- Context managers (`with`)
- Reading and writing methods
- Encodings and explicit `encoding="utf-8"`; Python 3.15's default UTF-8 mode affects text I/O, not the source-encoding rule
- `pathlib.Path`
- `os` and `os.path` basics
- Working with CSV, JSON, and TOML (`tomllib`)
- Temporary files

### Chapter 13: Errors and Exceptions

- Syntax errors vs exceptions
- `try` / `except` / `else` / `finally`
- Multiple and grouped exceptions
- `raise`, `raise ... from`
- Built-in exception hierarchy
- Custom exceptions
- `assert`
- Exception groups and `except*` (3.11)
- `add_note()` (3.11)
- Improved error messages (3.10 to 3.15)
- Reading tracebacks

### Chapter 14: Debugging Basics

- Print debugging
- `pdb` and `breakpoint()`
- Remote attach to a running process with `pdb -p PID` (3.14)
- IDE debuggers
- `logging` introduction; see [Chapter 39](#chapter-39-logging-observability-and-production-practices) for production logging

---

## PART 2: Intermediate Python

### Chapter 15: Object-Oriented Programming

- Classes and objects
- `__init__`, `self`
- Instance vs class attributes
- Instance, class, and static methods
- Encapsulation and naming conventions (`_x`, `__x`)
- Properties (`@property`, setters, deleters)
- Inheritance, `super()`
- Method Resolution Order (MRO) and multiple inheritance
- Mixins
- Polymorphism and duck typing
- Abstract base classes (`abc`)
- Composition vs inheritance
- `__slots__`

### Chapter 16: Special (Dunder) Methods

- `__str__` vs `__repr__`
- Comparison and arithmetic operators
- Container methods (`__len__ __getitem__ __iter__ __contains__`)
- `__call__`
- `__enter__` / `__exit__`
- `__hash__` and `__eq__`
- `__bool__`
- `__format__`
- Attribute access (`__getattr__`, `__getattribute__`, `__setattr__`)
- Operator overloading best practices

### Chapter 17: Dataclasses and Modern Data Modeling

- Data-model design: identity vs value objects, invariants, validation, and mutable defaults
- `dataclasses` overview: generated methods, field defaults, initialization hooks, and frozen/slotted models
- `namedtuple` vs `NamedTuple` vs `TypedDict` vs dataclass
- `enum` overview: named choices and flags, with representative types and limitations
- `sentinel` built-in (new in 3.15)

### Chapter 18: Iterators and Generators

- Iterator protocol (`__iter__`, `__next__`)
- Generator functions and `yield`
- `yield from`
- Generator `send`, `throw`, `close`
- Lazy evaluation and memory efficiency
- `itertools` overview: common iteration patterns, representative helpers, and infinite-iterator pitfalls
- Infinite sequences

### Chapter 19: Decorators and Closures

- Closures, variable capture, late binding in loops, and ways to bind values explicitly
- Function decorators
- `functools.wraps`
- Decorators with arguments
- Class decorators
- Stacking decorators
- Decorating methods
- `functools` overview: caching, partial application, dispatch, and ordering helpers; see [Chapter 35](#chapter-35-performance-and-profiling) for caching trade-offs

### Chapter 20: Context Managers

- `with` statement internals
- Class-based context managers
- `contextlib` overview: generator-based context managers, dynamic resource cleanup, and exception suppression
- Parenthesized multi-context `with` (3.10)
- Async context managers (introduction; full protocol and cancellation behavior in [Chapter 33](#chapter-33-asynchronous-programming-asyncio))

### Chapter 21: Type Hints (Static Typing)

- Why type hints, and runtime behavior
- Basic annotations
- `typing`: `Optional`, `Union`, `Any`, `Callable`, `Literal`, `Final`, `ClassVar`, `Annotated`, `TypeAlias`
- Built-in generics (`list[int]`, `dict[str, int]`) and `X | Y` unions
- Generics, `TypeVar`, `ParamSpec`, `TypeVarTuple`
- Protocols (structural typing)
- `TypedDict`, `Required`, `NotRequired`
- `Self`, `override`, `TypeGuard`, `TypeIs`
- New generic and `type` statement syntax (3.12)
- `TypeForm` (3.15)
- Deferred evaluation of annotations (3.14) and the `annotationlib` module
- Type checkers: mypy and pyright (purpose, brief workflow, and links to configuration documentation)
- Gradual typing strategy

### Chapter 22: Standard Library Essentials

Treat each group as a concise guide to choosing a module. Link to the primary chapters above for concepts already covered there.

- `os`, `sys`, `pathlib`, `shutil`, `glob`, `fnmatch`
- `datetime`, `time`, `zoneinfo`, `calendar`
- `math`, `random`, `statistics`, `decimal`, `fractions`, `secrets`
- `collections` (`Counter defaultdict deque OrderedDict ChainMap`)
- `heapq`, `bisect`, `array`, `queue`
- `re` overview: matching and extraction use cases, a small pattern example, readability and performance limitations
- `json`, `csv`, `sqlite3`, `pickle` (and its security risks), `tomllib`
- `argparse`, `logging`, `subprocess`, `textwrap`, `string`
- `uuid`, `hashlib`, `hmac`, `base64`
- `urllib`, `http`, `socket`, `email`
- `zipfile`, `tarfile`, `gzip`, `bz2`, `lzma`, `compression.zstd` (3.14)
- `tempfile`, `io`, `struct`
- `graphlib`, `operator`, `copy`, `pprint`, `typing`
- Rich command-line interfaces (colored output in stdlib CLIs, 3.14)

### Chapter 23: Environments and Dependencies

- Why virtual environments
- `venv`
- Dependency workflows: declaring, resolving, locking, installing, and updating dependencies reproducibly
- `pip` overview: installation, requirements, constraints, and the limits of `freeze`
- `uv` overview: project environments, dependency locking, script execution, and interpreter management
- `pipx`
- `pyproject.toml` (`[project]`, `[build-system]`, `[tool.*]`)
- Dependency groups (PEP 735)
- Inline script metadata (PEP 723)
- Lock files (`uv.lock`, `pylock.toml`)
- Version specifiers
- PyPI

### Chapter 24: Code Quality Tooling

- PEP 8, PEP 257
- Formatters and linters (ruff, black)
- Static checking in the quality workflow; see [Chapter 21](#chapter-21-type-hints-static-typing)
- `pre-commit`
- Docstring conventions
- Code review habits

### Chapter 25: Testing

- Why test, and test types
- `unittest`
- Test design in depth: isolation, fixtures, parameterized cases, useful assertions, and maintainable test data
- `pytest` overview: how it supports those testing patterns, with brief examples and official documentation
- Mocking (`unittest.mock`, `monkeypatch`)
- Coverage
- Property-based testing (hypothesis)
- Test-driven development
- Testing exceptions, files, time, and network calls
- Continuous integration for tests

### Chapter 26: Working with Data Formats and the Web (Intro)

- HTTP basics
- `requests` and `httpx`
- REST API consumption
- JSON exchange overview; see [Chapter 12](#chapter-12-file-handling) for file handling
- Web scraping (BeautifulSoup, ethics, `robots.txt`)
- Environment variables and `.env`
- Configuration introduction; see [Chapter 39](#chapter-39-logging-observability-and-production-practices) for validation and precedence

### Chapter 27: Databases

- SQL fundamentals
- `sqlite3`
- Parameterized queries and SQL injection
- PostgreSQL and MySQL drivers
- ORMs: SQLAlchemy
- Migrations (Alembic)
- Transactions
- NoSQL overview

---

## PART 3: Advanced Python

### Chapter 28: The Python Data Model in Depth

- Object model, names, references, and garbage collection
- Reference counting and the cyclic GC (`gc`)
- `weakref`
- Memory model and `sys.getsizeof`
- Interning and small-int caching
- Object-model implications of copying; see [Chapter 7](#chapter-7-data-structures-lists-and-tuples) for copying behavior and pitfalls
- Descriptors (`__get__`, `__set__`, `__set_name__`)
- Attribute lookup order
- `__new__` vs `__init__`
- `__init_subclass__`
- `__class_getitem__`

### Chapter 29: Metaclasses and Metaprogramming

- `type` as a class factory
- Custom metaclasses
- Class creation process
- `__prepare__`
- Dynamic class creation
- `inspect`
- `ast` module
- `dis` module (bytecode)
- `exec`, `eval`, `compile` (and their risks)
- Import system and hooks (`importlib`, finders, loaders)
- Code generation

### Chapter 30: Concurrency Models Overview

- I/O-bound vs CPU-bound
- Threads, processes, async, and interpreters
- The GIL: what it is and what it affects
- Choosing a model
- Decision examples comparing workload, isolation, shared state, cancellation, and operational cost; reuse this framework in Chapters 31–34

### Chapter 31: Threading

- `threading` overview: workers and synchronization primitives, with representative examples
- Thread safety and race conditions
- Deadlocks
- `queue.Queue`
- Thread pools
- `concurrent.futures.ThreadPoolExecutor`
- Thread-local data

### Chapter 32: Multiprocessing

- `multiprocessing` overview: workers, pools, communication, and shared-memory facilities
- Start methods (fork, spawn, forkserver)
- `ProcessPoolExecutor`
- Pickling constraints
- Inter-process communication

### Chapter 33: Asynchronous Programming (asyncio)

- Coroutines, `async` / `await`
- Event loop
- Tasks and `create_task`
- Structured concurrency, task lifetime, failure propagation, and timeout design; brief `gather`, `TaskGroup`, and `timeout` examples
- Cancellation
- Async iterators and generators
- Async context managers
- Synchronization primitives
- Queues
- Streams and subprocess APIs (overview)
- Running blocking code (`to_thread`, executors)
- Common mistakes
- Debugging async code
- asyncio introspection tools (`python -m asyncio ps` / `pstree`, 3.14)
- Async libraries: aiohttp, httpx async

### Chapter 34: Free-Threaded Python and Multiple Interpreters

- Free-threaded (no-GIL) builds: officially supported since 3.14
- Single-thread performance trade-offs
- Compatibility of C extensions and `abi3t` stable ABI (3.15)
- Thread-safety considerations in your own code
- Subinterpreters and the `concurrent.interpreters` module (3.14)
- Apply the [Chapter 30](#chapter-30-concurrency-models-overview) decision framework to free-threaded builds and multiple interpreters

### Chapter 35: Performance and Profiling

- Measuring first: `timeit`
- `cProfile` and `pstats`
- The new `profiling` package and the Tachyon sampling profiler (3.15)
- Memory profiling: `tracemalloc`
- Use complexity analysis from [Chapter 41](#chapter-41-algorithms-and-data-structures-in-python) to interpret measurements
- Data-structure choice
- Caching and memoization
- Generators for memory
- `__slots__`
- String-building patterns
- Vectorization
- Lazy imports for startup time (3.15)
- Experimental JIT compiler and interpreter improvements (3.13 to 3.15)
- Benchmarking responsibly

### Chapter 36: Extending and Embedding

- Calling C from Python: `ctypes`, `cffi`
- Cython
- C extension modules and the C API
- Stable ABI (`abi3`, `abi3t`)
- Rust extensions (PyO3, maturin)
- Embedding Python
- Building wheels with cibuildwheel (overview)
- Numba (overview)

### Chapter 37: Packaging and Distribution

- Project layouts (src layout)
- Build backends (hatchling, setuptools, flit, and others)
- Building sdists and wheels (`uv build`, `python -m build`)
- Entry points and CLI scripts
- Versioning (SemVer, PEP 440)
- Publishing to PyPI and TestPyPI (`uv publish`, `twine`)
- Trusted publishing with GitHub Actions
- Licensing
- Private indexes
- Binary wheels and platform tags
- Making a PyPI-friendly README

### Chapter 38: Security

- Input validation
- Injection (SQL, command, template)
- `subprocess` safety
- Unsafe deserialization (`pickle`, `yaml`)
- `secrets` and password hashing
- Secure randomness
- Dependency vulnerability scanning
- Supply-chain security (pinning, hashes, lock files)
- Secrets management
- T-strings and context-aware processing: safety depends on the processor and correct escaping or parameterization; t-strings alone do not prevent injection (see [PEP 750 security implications](https://peps.python.org/pep-0750/#security-implications))
- OWASP basics for Python

### Chapter 39: Logging, Observability, and Production Practices

- Logging design: useful events, severity, context, sensitive-data handling, and actionable failures
- `logging` overview: loggers, handlers, formatters, and levels; keep API configuration examples brief
- Structured logging
- Application configuration: sources, explicit precedence, validation, and safe handling of secrets
- Metrics and tracing (OpenTelemetry)
- Error tracking
- Environment-based configuration and deployment overrides
- Twelve-factor principles
- Graceful shutdown and signals

### Chapter 40: Design Patterns and Architecture

- SOLID principles
- Creational, structural, and behavioral patterns in Python
- Dependency injection
- Repository and service layers
- Clean/hexagonal architecture
- Event-driven design
- Plugins
- API design
- Refactoring
- Code smells
- Technical debt

### Chapter 41: Algorithms and Data Structures in Python

- Complexity analysis
- Searching and sorting
- Recursion and dynamic programming
- Graphs, trees, heaps, tries
- Hash tables
- Linked lists
- Stacks and queues
- Greedy and backtracking
- `bisect`, `heapq`, `collections.deque`
- Interview-style practice

---

## PART 4: Applied Domains

These chapters are high-level maps of each domain: typical problems, major tools, selection trade-offs, prerequisites, and official documentation. For deeper backend and AI study, see the [Backend TOC](../backend/README.md) and [Generative AI TOC](../gen_ai/README.md).

### Chapter 42: Web Development

- HTTP, WSGI, ASGI
- Flask
- Django (integrated web framework and common use cases)
- FastAPI (type-driven API framework and common use cases)
- Authentication and authorization (sessions, JWT, OAuth2)
- Templating (Jinja2)
- Background tasks and queues (Celery and alternatives)
- WebSockets
- API documentation (OpenAPI)
- Deployment (Gunicorn, Uvicorn)

### Chapter 43: Data Science and Analysis

- NumPy
- pandas
- Visualization: matplotlib, seaborn, plotly
- Jupyter notebooks
- Data cleaning
- Polars
- Statistics with Python
- Working with large datasets

### Chapter 44: Machine Learning and AI

- scikit-learn
- Deep learning frameworks: PyTorch, TensorFlow/Keras
- Model evaluation
- Feature engineering
- NLP
- Working with LLM APIs from Python
- Experiment tracking
- Model serving

### Chapter 45: Automation and Scripting

- File and folder automation
- CLI tools: argparse, click, typer
- Scheduling
- Email automation
- Web automation: Selenium, Playwright
- Excel and PDF automation
- System administration scripts
- Inline-metadata scripts run with `uv run`

### Chapter 46: Networking and Systems

- `socket` programming
- Servers and clients
- `asyncio` networking
- SSH and remote execution
- Concurrency in network services
- Protocols

### Chapter 47: Desktop, GUI, and Games

- `tkinter`
- Qt for Python
- Other GUI toolkits
- `pygame`

### Chapter 48: DevOps and Deployment

- Git and GitHub workflows
- Docker for Python (multi-stage builds, uv in Docker)
- CI/CD (GitHub Actions)
- Cloud deployment
- Infrastructure as code with Python
- Configuration management
- Monitoring

---

## PART 5: What's New (Language Evolution by Version)

### Chapter 49: Version-by-Version Feature Reference

- **3.8:** walrus `:=`, positional-only parameters, f-string `=`
- **3.9:** dict `|` and `|=`, built-in generics, `zoneinfo`, `graphlib`, string prefix/suffix removal
- **3.10:** `match`/`case`, `X | Y` unions, parenthesized context managers, better error messages
- **3.11:** exception groups and `except*`, `tomllib`, `TaskGroup`, `add_note`, faster CPython
- **3.12:** new generic syntax and `type` statement, f-string grammar changes
- **3.13:** new REPL, experimental free-threaded build, experimental JIT
- **3.14:** template strings (PEP 750), deferred annotations (PEP 649/749) and `annotationlib`, `concurrent.interpreters` (PEP 734), `compression.zstd`, officially supported free-threading (PEP 779), safe external debugger interface (PEP 768), asyncio introspection, colored CLIs, REPL syntax highlighting
- **3.15:** explicit lazy imports (PEP 810), `frozendict` (PEP 814), `sentinel` (PEP 661), profiling package and Tachyon (PEP 799), default UTF-8 mode for text I/O (PEP 686), unpacking in comprehensions, `abi3t` stable ABI (PEP 803/820/793), upgraded JIT, `TypeForm`, macOS installers with free-threading support, more color and improved error messages

Check the [official What's New reference](https://docs.python.org/3/whatsnew/) for release details. Feature availability here does not imply that older Python versions remain supported.

### Chapter 50: Migration and Maintenance

- Reading "What's New" documents
- Deprecations and removals (including "Pending removal" lists)
- Porting guides
- Supporting multiple Python versions (support matrix, dropping old versions)
- Testing against pre-releases in CI
- Python Enhancement Proposals (PEPs): how to read them
- Release schedule and support windows

---

## PART 6: Capstone Projects

Each project should state prerequisites, requirements, milestones, design trade-offs, and acceptance criteria. Include relevant tests and failure cases; link back to teaching chapters instead of repeating library documentation.

### Chapter 51: Beginner Projects

- Number guessing game
- To-do CLI app
- Text-file word counter
- Simple calculator
- Contact book with JSON storage

### Chapter 52: Intermediate Projects

- Web scraper with data export
- REST API with FastAPI and a database
- Automation script suite
- Data analysis report with pandas
- Dataclass-based inventory system with tests

### Chapter 53: Advanced Projects

- Async web crawler
- Packaged CLI tool published to PyPI
- Full-stack Django application, containerized with CI/CD
- Concurrent task queue
- Profiled and optimized data pipeline
- Type-checked library with full test suite, docs, and release automation

---

## PART 7: Learning Resources and Practice

### Chapter 54: Official and Reference Material

- Official Python docs: Tutorial, Library Reference, Language Reference, HOWTOs, Glossary
- Python Packaging User Guide
- PEP index
- Static Typing with Python guide
- Python Developer's Guide

### Chapter 55: Practice and Growth Path

- Coding exercise platforms
- Reading open-source code
- Contributing to open source
- Code review practice
- Community: Python Software Foundation, PyCon, forums
