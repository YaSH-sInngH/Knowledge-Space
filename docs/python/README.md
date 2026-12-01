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

This README remains the TOC. Write one Markdown file per numbered section in this directory and link its numbered title here when the file exists.

### Section Numbers and Filenames

- Use `chapter.section` for sections, such as `1.1` and `1.2`, and `chapter.section.topic` for nested topics, such as `0.1.1`.
- Name section files `p3c<chapter>.<section>-<lowercase-hyphenated-title>.md`. The `p3` prefix identifies Python; it stays the same across all TOC parts.
- Examples: `1.1 print()` → `p3c1.1-print.md`; `1.2 Comments and docstrings` → `p3c1.2-comments-and-docstrings.md`; `0.1 What Python Is` → `p3c0.1-what-python-is.md`.
- Keep nested topics within their parent section file by default. For example, topic `0.1.1` belongs in the `0.1` section file.
- Use concise descriptive slugs, lowercase letters, digits, and hyphens; omit Markdown markup and punctuation from the title portion of filenames.
- Preserve section identifiers when adding content; append new sections where practical. If numbering changes, update affected filenames and links together.
- Create content links only after the target files exist; do not add placeholder links or empty lesson files.

### Learning Sequence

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

### Chapter 0: Orientation

- 0.1 What Python Is

    - 0.1.1 Interpreted, high-level, general-purpose, dynamically typed
    - 0.1.2 CPython vs other implementations
    - 0.1.3 Python 2 vs Python 3 (2.7 is legacy)
    - 0.1.4 Release cycle: yearly releases, bugfix phase, security-only phase, end-of-life

- 0.2 Installing and Setting Up

    - 0.2.1 Installing from python.org, OS package managers, version managers
    - 0.2.2 Installing and managing interpreters with uv
    - 0.2.3 Checking the version (`python --version`, `python3 --version`)
    - 0.2.4 Multiple Python versions side by side
    - 0.2.5 First project environment: create a local `.venv`, select its interpreter, and run a script within it
    - 0.2.6 Why project dependencies should be isolated; see [Chapter 23](#chapter-23-environments-and-dependencies) for the full workflow
    - 0.2.7 Free-threaded builds (brief orientation; optional advanced path in Chapter 34)

- 0.3 Running Python

    - 0.3.1 The interactive interpreter (REPL), including the colorized REPL
    - 0.3.2 Running scripts
    - 0.3.3 `python -m module`
    - 0.3.4 `python -c`
    - 0.3.5 Command-line options and environment variables
    - 0.3.6 Source-file encoding (UTF-8 by default in Python 3; distinct from text I/O defaults in Chapter 12); see the [source encoding reference](https://docs.python.org/3/reference/lexical_analysis.html#encoding-declarations)
    - 0.3.7 Editors and IDEs (VS Code, PyCharm, Jupyter)
    - 0.3.8 `help()` and `dir()`
    - 0.3.9 Reading the official docs

---

## PART 1: Python Basics

### Chapter 1: First Program and Syntax

- 1.1 `print()`
- 1.2 Comments and docstrings
- 1.3 Indentation rules
- 1.4 Statements, expressions, line continuation
- 1.5 Identifiers and naming rules
- 1.6 Keywords and soft keywords (`match` / `case`: 3.10+, `type`: 3.12+, `lazy`: 3.15+)
- 1.7 PEP 8 introduction

### Chapter 2: Variables and Data Types

- 2.1 Variables, assignment, multiple assignment, swapping
- 2.2 Dynamic typing and `type()`
- 2.3 Names vs objects, `id()`, `is` vs `==`
- 2.4 Mutable vs immutable
- 2.5 Aliasing: multiple names can refer to the same object
- 2.6 Numbers: `int` (arbitrary precision), `float`, `complex`
- 2.7 `bool`, `None`
- 2.8 Type conversion and casting
- 2.9 Floating-point precision issues
- 2.10 `Decimal` and `Fraction` (introduction)
- 2.11 Constants (convention)

### Chapter 3: Operators

- 3.1 Arithmetic (`+ - * / // % **`)
- 3.2 Comparison and chained comparison
- 3.3 Logical (`and or not`), short-circuit evaluation
- 3.4 Bitwise (`& | ^ ~ << >>`)
- 3.5 Assignment and augmented assignment
- 3.6 Identity (`is`) and membership (`in`)
- 3.7 Walrus operator `:=`
- 3.8 Operator precedence
- 3.9 Truthiness and falsiness

### Chapter 4: Strings

- 4.1 Creating strings: single, double, triple quotes, raw strings
- 4.2 Escape sequences
- 4.3 Indexing and slicing
- 4.4 Immutability
- 4.5 Common methods (`split join strip replace find startswith` and others)
- 4.6 Formatting: `%`, `str.format()`, f-strings (including f-string syntax changes in 3.12), format spec mini-language
- 4.7 Template strings (t-strings, added in 3.14)
- 4.8 Unicode and encoding basics, `bytes` vs `str`

### Chapter 5: Input and Output

- 5.1 `input()`
- 5.2 `print()` arguments (`sep`, `end`, `file`, `flush`)
- 5.3 Formatted output

### Chapter 6: Control Flow

- 6.1 `if` / `elif` / `else`
- 6.2 Conditional expressions (ternary)
- 6.3 `while` loops
- 6.4 `for` loops
- 6.5 `range()`
- 6.6 `break`, `continue`
- 6.7 Loop `else`
- 6.8 `pass`
- 6.9 Nested loops
- 6.10 Pitfalls when modifying a collection during iteration
- 6.11 `match` / `case` structural pattern matching (added in 3.10): literal, capture, sequence, mapping, class, OR, guard, wildcard patterns

### Chapter 7: Data Structures: Lists and Tuples

- 7.1 Lists: creation, indexing, slicing, methods, copying (shallow vs deep), sorting (`sort` vs `sorted`, `key`, `reverse`), stacks, and queue trade-offs (brief `collections.deque` overview)
- 7.2 Tuples: immutability, packing and unpacking, extended unpacking (`first, *rest = values`), single-element tuples
- 7.3 Named tuples (introduction)
- 7.4 Nested structures: shared mutable elements, repeated-list pitfalls, and why an immutable tuple can contain mutable objects

### Chapter 8: Data Structures: Dictionaries, Sets, and Frozen Types

- 8.1 Dictionaries: creation, access, `get`, `setdefault`, `update`, `pop`, views (`keys values items`), insertion order, merge operators `|` and `|=`
- 8.2 Sets: set operations, set methods
- 8.3 `frozenset`
- 8.4 `frozendict` (new built-in type in 3.15)
- 8.5 Hashability
- 8.6 Choosing the right data structure

### Chapter 9: Comprehensions and Iteration

- 9.1 List, dict, and set comprehensions
- 9.2 Generator expressions
- 9.3 Nested comprehensions and conditionals
- 9.4 Unpacking inside comprehensions (new in 3.15)
- 9.5 `enumerate`, `zip`, `reversed`, `sorted`
- 9.6 Iterables vs iterators
- 9.7 `any`, `all`, `sum`, `min`, `max`, `map`, `filter`

### Chapter 10: Functions

- 10.1 Defining and calling functions
- 10.2 Parameters vs arguments
- 10.3 Argument passing: object sharing, mutation vs rebinding, and effects visible to the caller
- 10.4 Default values (and the mutable default pitfall)
- 10.5 Keyword arguments
- 10.6 Positional-only (`/`) and keyword-only (`*`) parameters
- 10.7 `*args` and `**kwargs`; unpacking positional and keyword arguments at call sites
- 10.8 Return values and multiple returns
- 10.9 Docstrings
- 10.10 Scope: LEGB, `global`, `nonlocal`
- 10.11 Lambda functions
- 10.12 First-class functions
- 10.13 Recursion and recursion limit
- 10.14 Annotations (introduction)
- 10.15 First testing exercise: check a pure function's expected result, boundary inputs, and an expected failure; briefly introduce a test runner (full treatment in [Chapter 25](#chapter-25-testing))

### Chapter 11: Modules and Packages

- 11.1 `import` forms (`import x`, `from x import y`, `as`)
- 11.2 Module search path (`sys.path`)
- 11.3 `if __name__ == "__main__":`
- 11.4 Writing your own modules
- 11.5 Packages and `__init__.py`
- 11.6 Relative vs absolute imports
- 11.7 Import-time execution and side effects, module caching, circular imports, and standard-library name shadowing
- 11.8 Namespace packages
- 11.9 Lazy imports (`lazy import`, PEP 810, new in 3.15)
- 11.10 Standard library overview (`dir()`, `help()`)

### Chapter 12: File Handling

- 12.1 `open()` and modes
- 12.2 Text vs binary
- 12.3 Context managers (`with`)
- 12.4 Reading and writing methods
- 12.5 Encodings and explicit `encoding="utf-8"`; Python 3.15's default UTF-8 mode affects text I/O, not the source-encoding rule
- 12.6 `pathlib.Path`
- 12.7 `os` and `os.path` basics
- 12.8 Working with CSV, JSON, and TOML (`tomllib`)
- 12.9 Temporary files

### Chapter 13: Errors and Exceptions

- 13.1 Syntax errors vs exceptions
- 13.2 `try` / `except` / `else` / `finally`
- 13.3 Multiple and grouped exceptions
- 13.4 `raise`, `raise ... from`
- 13.5 Built-in exception hierarchy
- 13.6 Custom exceptions
- 13.7 `assert`
- 13.8 Exception groups and `except*` (3.11)
- 13.9 `add_note()` (3.11)
- 13.10 Improved error messages (3.10 to 3.15)
- 13.11 Reading tracebacks

### Chapter 14: Debugging Basics

- 14.1 Print debugging
- 14.2 `pdb` and `breakpoint()`
- 14.3 Remote attach to a running process with `pdb -p PID` (3.14)
- 14.4 IDE debuggers
- 14.5 `logging` introduction; see [Chapter 39](#chapter-39-logging-observability-and-production-practices) for production logging

---

## PART 2: Intermediate Python

### Chapter 15: Object-Oriented Programming

- 15.1 Classes and objects
- 15.2 `__init__`, `self`
- 15.3 Instance vs class attributes
- 15.4 Instance, class, and static methods
- 15.5 Encapsulation and naming conventions (`_x`, `__x`)
- 15.6 Properties (`@property`, setters, deleters)
- 15.7 Inheritance, `super()`
- 15.8 Method Resolution Order (MRO) and multiple inheritance
- 15.9 Mixins
- 15.10 Polymorphism and duck typing
- 15.11 Abstract base classes (`abc`)
- 15.12 Composition vs inheritance
- 15.13 `__slots__`

### Chapter 16: Special (Dunder) Methods

- 16.1 `__str__` vs `__repr__`
- 16.2 Comparison and arithmetic operators
- 16.3 Container methods (`__len__ __getitem__ __iter__ __contains__`)
- 16.4 `__call__`
- 16.5 `__enter__` / `__exit__`
- 16.6 `__hash__` and `__eq__`
- 16.7 `__bool__`
- 16.8 `__format__`
- 16.9 Attribute access (`__getattr__`, `__getattribute__`, `__setattr__`)
- 16.10 Operator overloading best practices

### Chapter 17: Dataclasses and Modern Data Modeling

- 17.1 Data-model design: identity vs value objects, invariants, validation, and mutable defaults
- 17.2 `dataclasses` overview: generated methods, field defaults, initialization hooks, and frozen/slotted models
- 17.3 `namedtuple` vs `NamedTuple` vs `TypedDict` vs dataclass
- 17.4 `enum` overview: named choices and flags, with representative types and limitations
- 17.5 `sentinel` built-in (new in 3.15)

### Chapter 18: Iterators and Generators

- 18.1 Iterator protocol (`__iter__`, `__next__`)
- 18.2 Generator functions and `yield`
- 18.3 `yield from`
- 18.4 Generator `send`, `throw`, `close`
- 18.5 Lazy evaluation and memory efficiency
- 18.6 `itertools` overview: common iteration patterns, representative helpers, and infinite-iterator pitfalls
- 18.7 Infinite sequences

### Chapter 19: Decorators and Closures

- 19.1 Closures, variable capture, late binding in loops, and ways to bind values explicitly
- 19.2 Function decorators
- 19.3 `functools.wraps`
- 19.4 Decorators with arguments
- 19.5 Class decorators
- 19.6 Stacking decorators
- 19.7 Decorating methods
- 19.8 `functools` overview: caching, partial application, dispatch, and ordering helpers; see [Chapter 35](#chapter-35-performance-and-profiling) for caching trade-offs

### Chapter 20: Context Managers

- 20.1 `with` statement internals
- 20.2 Class-based context managers
- 20.3 `contextlib` overview: generator-based context managers, dynamic resource cleanup, and exception suppression
- 20.4 Parenthesized multi-context `with` (3.10)
- 20.5 Async context managers (introduction; full protocol and cancellation behavior in [Chapter 33](#chapter-33-asynchronous-programming-asyncio))

### Chapter 21: Type Hints (Static Typing)

- 21.1 Why type hints, and runtime behavior
- 21.2 Basic annotations
- 21.3 `typing`: `Optional`, `Union`, `Any`, `Callable`, `Literal`, `Final`, `ClassVar`, `Annotated`, `TypeAlias`
- 21.4 Built-in generics (`list[int]`, `dict[str, int]`) and `X | Y` unions
- 21.5 Generics, `TypeVar`, `ParamSpec`, `TypeVarTuple`
- 21.6 Protocols (structural typing)
- 21.7 `TypedDict`, `Required`, `NotRequired`
- 21.8 `Self`, `override`, `TypeGuard`, `TypeIs`
- 21.9 New generic and `type` statement syntax (3.12)
- 21.10 `TypeForm` (3.15)
- 21.11 Deferred evaluation of annotations (3.14) and the `annotationlib` module
- 21.12 Type checkers: mypy and pyright (purpose, brief workflow, and links to configuration documentation)
- 21.13 Gradual typing strategy

### Chapter 22: Standard Library Essentials

Treat each group as a concise guide to choosing a module. Link to the primary chapters above for concepts already covered there.

- 22.1 `os`, `sys`, `pathlib`, `shutil`, `glob`, `fnmatch`
- 22.2 `datetime`, `time`, `zoneinfo`, `calendar`
- 22.3 `math`, `random`, `statistics`, `decimal`, `fractions`, `secrets`
- 22.4 `collections` (`Counter defaultdict deque OrderedDict ChainMap`)
- 22.5 `heapq`, `bisect`, `array`, `queue`
- 22.6 `re` overview: matching and extraction use cases, a small pattern example, readability and performance limitations
- 22.7 `json`, `csv`, `sqlite3`, `pickle` (and its security risks), `tomllib`
- 22.8 `argparse`, `logging`, `subprocess`, `textwrap`, `string`
- 22.9 `uuid`, `hashlib`, `hmac`, `base64`
- 22.10 `urllib`, `http`, `socket`, `email`
- 22.11 `zipfile`, `tarfile`, `gzip`, `bz2`, `lzma`, `compression.zstd` (3.14)
- 22.12 `tempfile`, `io`, `struct`
- 22.13 `graphlib`, `operator`, `copy`, `pprint`, `typing`
- 22.14 Rich command-line interfaces (colored output in stdlib CLIs, 3.14)

### Chapter 23: Environments and Dependencies

- 23.1 Why virtual environments
- 23.2 `venv`
- 23.3 Dependency workflows: declaring, resolving, locking, installing, and updating dependencies reproducibly
- 23.4 `pip` overview: installation, requirements, constraints, and the limits of `freeze`
- 23.5 `uv` overview: project environments, dependency locking, script execution, and interpreter management
- 23.6 `pipx`
- 23.7 `pyproject.toml` (`[project]`, `[build-system]`, `[tool.*]`)
- 23.8 Dependency groups (PEP 735)
- 23.9 Inline script metadata (PEP 723)
- 23.10 Lock files (`uv.lock`, `pylock.toml`)
- 23.11 Version specifiers
- 23.12 PyPI

### Chapter 24: Code Quality Tooling

- 24.1 PEP 8, PEP 257
- 24.2 Formatters and linters (ruff, black)
- 24.3 Static checking in the quality workflow; see [Chapter 21](#chapter-21-type-hints-static-typing)
- 24.4 `pre-commit`
- 24.5 Docstring conventions
- 24.6 Code review habits

### Chapter 25: Testing

- 25.1 Why test, and test types
- 25.2 `unittest`
- 25.3 Test design in depth: isolation, fixtures, parameterized cases, useful assertions, and maintainable test data
- 25.4 `pytest` overview: how it supports those testing patterns, with brief examples and official documentation
- 25.5 Mocking (`unittest.mock`, `monkeypatch`)
- 25.6 Coverage
- 25.7 Property-based testing (hypothesis)
- 25.8 Test-driven development
- 25.9 Testing exceptions, files, time, and network calls
- 25.10 Continuous integration for tests

### Chapter 26: Working with Data Formats and the Web (Intro)

- 26.1 HTTP basics
- 26.2 `requests` and `httpx`
- 26.3 REST API consumption
- 26.4 JSON exchange overview; see [Chapter 12](#chapter-12-file-handling) for file handling
- 26.5 Web scraping (BeautifulSoup, ethics, `robots.txt`)
- 26.6 Environment variables and `.env`
- 26.7 Configuration introduction; see [Chapter 39](#chapter-39-logging-observability-and-production-practices) for validation and precedence

### Chapter 27: Databases

- 27.1 SQL fundamentals
- 27.2 `sqlite3`
- 27.3 Parameterized queries and SQL injection
- 27.4 PostgreSQL and MySQL drivers
- 27.5 ORMs: SQLAlchemy
- 27.6 Migrations (Alembic)
- 27.7 Transactions
- 27.8 NoSQL overview

---

## PART 3: Advanced Python

### Chapter 28: The Python Data Model in Depth

- 28.1 Object model, names, references, and garbage collection
- 28.2 Reference counting and the cyclic GC (`gc`)
- 28.3 `weakref`
- 28.4 Memory model and `sys.getsizeof`
- 28.5 Interning and small-int caching
- 28.6 Object-model implications of copying; see [Chapter 7](#chapter-7-data-structures-lists-and-tuples) for copying behavior and pitfalls
- 28.7 Descriptors (`__get__`, `__set__`, `__set_name__`)
- 28.8 Attribute lookup order
- 28.9 `__new__` vs `__init__`
- 28.10 `__init_subclass__`
- 28.11 `__class_getitem__`

### Chapter 29: Metaclasses and Metaprogramming

- 29.1 `type` as a class factory
- 29.2 Custom metaclasses
- 29.3 Class creation process
- 29.4 `__prepare__`
- 29.5 Dynamic class creation
- 29.6 `inspect`
- 29.7 `ast` module
- 29.8 `dis` module (bytecode)
- 29.9 `exec`, `eval`, `compile` (and their risks)
- 29.10 Import system and hooks (`importlib`, finders, loaders)
- 29.11 Code generation

### Chapter 30: Concurrency Models Overview

- 30.1 I/O-bound vs CPU-bound
- 30.2 Threads, processes, async, and interpreters
- 30.3 The GIL: what it is and what it affects
- 30.4 Choosing a model
- 30.5 Decision examples comparing workload, isolation, shared state, cancellation, and operational cost; reuse this framework in Chapters 31–34

### Chapter 31: Threading

- 31.1 `threading` overview: workers and synchronization primitives, with representative examples
- 31.2 Thread safety and race conditions
- 31.3 Deadlocks
- 31.4 `queue.Queue`
- 31.5 Thread pools
- 31.6 `concurrent.futures.ThreadPoolExecutor`
- 31.7 Thread-local data

### Chapter 32: Multiprocessing

- 32.1 `multiprocessing` overview: workers, pools, communication, and shared-memory facilities
- 32.2 Start methods (fork, spawn, forkserver)
- 32.3 `ProcessPoolExecutor`
- 32.4 Pickling constraints
- 32.5 Inter-process communication

### Chapter 33: Asynchronous Programming (asyncio)

- 33.1 Coroutines, `async` / `await`
- 33.2 Event loop
- 33.3 Tasks and `create_task`
- 33.4 Structured concurrency, task lifetime, failure propagation, and timeout design; brief `gather`, `TaskGroup`, and `timeout` examples
- 33.5 Cancellation
- 33.6 Async iterators and generators
- 33.7 Async context managers
- 33.8 Synchronization primitives
- 33.9 Queues
- 33.10 Streams and subprocess APIs (overview)
- 33.11 Running blocking code (`to_thread`, executors)
- 33.12 Common mistakes
- 33.13 Debugging async code
- 33.14 asyncio introspection tools (`python -m asyncio ps` / `pstree`, 3.14)
- 33.15 Async libraries: aiohttp, httpx async

### Chapter 34: Free-Threaded Python and Multiple Interpreters

- 34.1 Free-threaded (no-GIL) builds: officially supported since 3.14
- 34.2 Single-thread performance trade-offs
- 34.3 Compatibility of C extensions and `abi3t` stable ABI (3.15)
- 34.4 Thread-safety considerations in your own code
- 34.5 Subinterpreters and the `concurrent.interpreters` module (3.14)
- 34.6 Apply the [Chapter 30](#chapter-30-concurrency-models-overview) decision framework to free-threaded builds and multiple interpreters

### Chapter 35: Performance and Profiling

- 35.1 Measuring first: `timeit`
- 35.2 `cProfile` and `pstats`
- 35.3 The new `profiling` package and the Tachyon sampling profiler (3.15)
- 35.4 Memory profiling: `tracemalloc`
- 35.5 Use complexity analysis from [Chapter 41](#chapter-41-algorithms-and-data-structures-in-python) to interpret measurements
- 35.6 Data-structure choice
- 35.7 Caching and memoization
- 35.8 Generators for memory
- 35.9 `__slots__`
- 35.10 String-building patterns
- 35.11 Vectorization
- 35.12 Lazy imports for startup time (3.15)
- 35.13 Experimental JIT compiler and interpreter improvements (3.13 to 3.15)
- 35.14 Benchmarking responsibly

### Chapter 36: Extending and Embedding

- 36.1 Calling C from Python: `ctypes`, `cffi`
- 36.2 Cython
- 36.3 C extension modules and the C API
- 36.4 Stable ABI (`abi3`, `abi3t`)
- 36.5 Rust extensions (PyO3, maturin)
- 36.6 Embedding Python
- 36.7 Building wheels with cibuildwheel (overview)
- 36.8 Numba (overview)

### Chapter 37: Packaging and Distribution

- 37.1 Project layouts (src layout)
- 37.2 Build backends (hatchling, setuptools, flit, and others)
- 37.3 Building sdists and wheels (`uv build`, `python -m build`)
- 37.4 Entry points and CLI scripts
- 37.5 Versioning (SemVer, PEP 440)
- 37.6 Publishing to PyPI and TestPyPI (`uv publish`, `twine`)
- 37.7 Trusted publishing with GitHub Actions
- 37.8 Licensing
- 37.9 Private indexes
- 37.10 Binary wheels and platform tags
- 37.11 Making a PyPI-friendly README

### Chapter 38: Security

- 38.1 Input validation
- 38.2 Injection (SQL, command, template)
- 38.3 `subprocess` safety
- 38.4 Unsafe deserialization (`pickle`, `yaml`)
- 38.5 `secrets` and password hashing
- 38.6 Secure randomness
- 38.7 Dependency vulnerability scanning
- 38.8 Supply-chain security (pinning, hashes, lock files)
- 38.9 Secrets management
- 38.10 T-strings and context-aware processing: safety depends on the processor and correct escaping or parameterization; t-strings alone do not prevent injection (see [PEP 750 security implications](https://peps.python.org/pep-0750/#security-implications))
- 38.11 OWASP basics for Python

### Chapter 39: Logging, Observability, and Production Practices

- 39.1 Logging design: useful events, severity, context, sensitive-data handling, and actionable failures
- 39.2 `logging` overview: loggers, handlers, formatters, and levels; keep API configuration examples brief
- 39.3 Structured logging
- 39.4 Application configuration: sources, explicit precedence, validation, and safe handling of secrets
- 39.5 Metrics and tracing (OpenTelemetry)
- 39.6 Error tracking
- 39.7 Environment-based configuration and deployment overrides
- 39.8 Twelve-factor principles
- 39.9 Graceful shutdown and signals

### Chapter 40: Design Patterns and Architecture

- 40.1 SOLID principles
- 40.2 Creational, structural, and behavioral patterns in Python
- 40.3 Dependency injection
- 40.4 Repository and service layers
- 40.5 Clean/hexagonal architecture
- 40.6 Event-driven design
- 40.7 Plugins
- 40.8 API design
- 40.9 Refactoring
- 40.10 Code smells
- 40.11 Technical debt

### Chapter 41: Algorithms and Data Structures in Python

- 41.1 Complexity analysis
- 41.2 Searching and sorting
- 41.3 Recursion and dynamic programming
- 41.4 Graphs, trees, heaps, tries
- 41.5 Hash tables
- 41.6 Linked lists
- 41.7 Stacks and queues
- 41.8 Greedy and backtracking
- 41.9 `bisect`, `heapq`, `collections.deque`
- 41.10 Interview-style practice

---

## PART 4: Applied Domains

These chapters are high-level maps of each domain: typical problems, major tools, selection trade-offs, prerequisites, and official documentation. For deeper backend and AI study, see the [Backend TOC](../backend/README.md) and [Generative AI TOC](../gen_ai/README.md).

### Chapter 42: Web Development

- 42.1 HTTP, WSGI, ASGI
- 42.2 Flask
- 42.3 Django (integrated web framework and common use cases)
- 42.4 FastAPI (type-driven API framework and common use cases)
- 42.5 Authentication and authorization (sessions, JWT, OAuth2)
- 42.6 Templating (Jinja2)
- 42.7 Background tasks and queues (Celery and alternatives)
- 42.8 WebSockets
- 42.9 API documentation (OpenAPI)
- 42.10 Deployment (Gunicorn, Uvicorn)

### Chapter 43: Data Science and Analysis

- 43.1 NumPy
- 43.2 pandas
- 43.3 Visualization: matplotlib, seaborn, plotly
- 43.4 Jupyter notebooks
- 43.5 Data cleaning
- 43.6 Polars
- 43.7 Statistics with Python
- 43.8 Working with large datasets

### Chapter 44: Machine Learning and AI

- 44.1 scikit-learn
- 44.2 Deep learning frameworks: PyTorch, TensorFlow/Keras
- 44.3 Model evaluation
- 44.4 Feature engineering
- 44.5 NLP
- 44.6 Working with LLM APIs from Python
- 44.7 Experiment tracking
- 44.8 Model serving

### Chapter 45: Automation and Scripting

- 45.1 File and folder automation
- 45.2 CLI tools: argparse, click, typer
- 45.3 Scheduling
- 45.4 Email automation
- 45.5 Web automation: Selenium, Playwright
- 45.6 Excel and PDF automation
- 45.7 System administration scripts
- 45.8 Inline-metadata scripts run with `uv run`

### Chapter 46: Networking and Systems

- 46.1 `socket` programming
- 46.2 Servers and clients
- 46.3 `asyncio` networking
- 46.4 SSH and remote execution
- 46.5 Concurrency in network services
- 46.6 Protocols

### Chapter 47: Desktop, GUI, and Games

- 47.1 `tkinter`
- 47.2 Qt for Python
- 47.3 Other GUI toolkits
- 47.4 `pygame`

### Chapter 48: DevOps and Deployment

- 48.1 Git and GitHub workflows
- 48.2 Docker for Python (multi-stage builds, uv in Docker)
- 48.3 CI/CD (GitHub Actions)
- 48.4 Cloud deployment
- 48.5 Infrastructure as code with Python
- 48.6 Configuration management
- 48.7 Monitoring

---

## PART 5: What's New (Language Evolution by Version)

### Chapter 49: Version-by-Version Feature Reference

- 49.1 **3.8:** walrus `:=`, positional-only parameters, f-string `=`
- 49.2 **3.9:** dict `|` and `|=`, built-in generics, `zoneinfo`, `graphlib`, string prefix/suffix removal
- 49.3 **3.10:** `match`/`case`, `X | Y` unions, parenthesized context managers, better error messages
- 49.4 **3.11:** exception groups and `except*`, `tomllib`, `TaskGroup`, `add_note`, faster CPython
- 49.5 **3.12:** new generic syntax and `type` statement, f-string grammar changes
- 49.6 **3.13:** new REPL, experimental free-threaded build, experimental JIT
- 49.7 **3.14:** template strings (PEP 750), deferred annotations (PEP 649/749) and `annotationlib`, `concurrent.interpreters` (PEP 734), `compression.zstd`, officially supported free-threading (PEP 779), safe external debugger interface (PEP 768), asyncio introspection, colored CLIs, REPL syntax highlighting
- 49.8 **3.15:** explicit lazy imports (PEP 810), `frozendict` (PEP 814), `sentinel` (PEP 661), profiling package and Tachyon (PEP 799), default UTF-8 mode for text I/O (PEP 686), unpacking in comprehensions, `abi3t` stable ABI (PEP 803/820/793), upgraded JIT, `TypeForm`, macOS installers with free-threading support, more color and improved error messages

Check the [official What's New reference](https://docs.python.org/3/whatsnew/) for release details. Feature availability here does not imply that older Python versions remain supported.

### Chapter 50: Migration and Maintenance

- 50.1 Reading "What's New" documents
- 50.2 Deprecations and removals (including "Pending removal" lists)
- 50.3 Porting guides
- 50.4 Supporting multiple Python versions (support matrix, dropping old versions)
- 50.5 Testing against pre-releases in CI
- 50.6 Python Enhancement Proposals (PEPs): how to read them
- 50.7 Release schedule and support windows

---

## PART 6: Capstone Projects

Each project should state prerequisites, requirements, milestones, design trade-offs, and acceptance criteria. Include relevant tests and failure cases; link back to teaching chapters instead of repeating library documentation.

### Chapter 51: Beginner Projects

- 51.1 Number guessing game
- 51.2 To-do CLI app
- 51.3 Text-file word counter
- 51.4 Simple calculator
- 51.5 Contact book with JSON storage

### Chapter 52: Intermediate Projects

- 52.1 Web scraper with data export
- 52.2 REST API with FastAPI and a database
- 52.3 Automation script suite
- 52.4 Data analysis report with pandas
- 52.5 Dataclass-based inventory system with tests

### Chapter 53: Advanced Projects

- 53.1 Async web crawler
- 53.2 Packaged CLI tool published to PyPI
- 53.3 Full-stack Django application, containerized with CI/CD
- 53.4 Concurrent task queue
- 53.5 Profiled and optimized data pipeline
- 53.6 Type-checked library with full test suite, docs, and release automation

---

## PART 7: Learning Resources and Practice

### Chapter 54: Official and Reference Material

- 54.1 Official Python docs: Tutorial, Library Reference, Language Reference, HOWTOs, Glossary
- 54.2 Python Packaging User Guide
- 54.3 PEP index
- 54.4 Static Typing with Python guide
- 54.5 Python Developer's Guide

### Chapter 55: Practice and Growth Path

- 55.1 Coding exercise platforms
- 55.2 Reading open-source code
- 55.3 Contributing to open source
- 55.4 Code review practice
- 55.5 Community: Python Software Foundation, PyCon, forums
