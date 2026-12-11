# CBSE Class 10 Mathematics — Real Numbers & Quadratic Equations (NCERT 2026-27 Detailed Outline)

## Chapter 1: Real Numbers
### 1. The Fundamental Theorem of Arithmetic
- **Statement**: Every composite number can be expressed (factorised) as a product of primes, and this factorisation is unique, apart from the order in which the prime factors occur.
- Example: `32760 = 2³ × 3² × 5 × 7 × 13`.
- **Prime vs Composite Numbers**: A prime number has exactly two distinct factors (1 and itself; smallest prime is 2, the only even prime). A composite number has more than two factors (smallest composite is 4). 1 is neither prime nor composite.
- **Factor Tree Method**: Systematic prime factorisation breaking composite numbers down to prime leaves.
- **Checking Trailing Zeros (e.g., `4^n` or `6^n` ending with digit 0)**: Any number ending with digit 0 must be divisible by 10 (`2 × 5`), so its prime factorisation must contain both `2` and `5`. Since `4^n = 2^(2n)` has only prime factor 2 (and by uniqueness of Fundamental Theorem of Arithmetic, 5 cannot appear), `4^n` can never end with 0 for any natural number `n`.
- **Composite Justification (e.g., `7 × 11 × 13 + 13`)**: Factor out common term `13(7 × 11 + 1) = 13 × 78`, showing > 2 factors -> composite.

### 2. HCF and LCM using Prime Factorisation
- **HCF (Highest Common Factor)**: Product of the **smallest power** of each **common prime factor** in the numbers.
- **LCM (Lowest Common Multiple)**: Product of the **greatest power** of each **prime factor** involved in the numbers.
- **Key Identity for Two Positive Integers `a` and `b`**:
  `HCF(a, b) × LCM(a, b) = a × b`
  - Important Warning / Common Mistake: For **three** positive integers `p, q, r`, `HCF(p, q, r) × LCM(p, q, r) ≠ p × q × r` in general!
- **Word Problem Applications**:
  - **LCM word problems**: Events repeating together (bells tolling at intervals, runners meeting at starting point on circular track, minimum room/tiles).
  - **HCF word problems**: Maximum equal capacity / largest size dividing given quantities exactly (maximum columns in a parade, largest measuring vessel, leaving remainders `r₁, r₂` -> `HCF(a - r₁, b - r₂)`).

### 3. Revisiting Irrational Numbers
- **Rational vs Irrational**: A rational number can be written in the form `p/q` where `p, q ∈ ℤ`, `q ≠ 0`, and `HCF(p, q) = 1` (coprime). Irrational numbers cannot be written in `p/q` form (non-terminating, non-repeating decimals like `√2, √3, √5, π`).
- **Theorem 1.2 (NCERT)**: Let `p` be a prime number. If `p` divides `a²`, then `p` divides `a`, where `a` is a positive integer. (Proof relies on Fundamental Theorem of Arithmetic: prime factors of `a²` are the same primes as `a` squared).
- **Proof by Contradiction (`√2`, `√3`, `√5` are irrational)**:
  1. Assume `√p = a/b` where `a, b` are coprime integers (`b ≠ 0`).
  2. Square both sides: `p b² = a²`, so `p` divides `a²` => `p` divides `a` (`a = p c`).
  3. Substitute back: `p b² = p² c² => b² = p c²`, so `p` divides `b²` => `p` divides `b`.
  4. Contradiction: `a` and `b` share common factor `p`, contradicting `HCF(a, b) = 1`. Thus `√p` is irrational.
- **Algebraic Irrational Combinations (`3 + 2√5`, `5 - √3`, `1/√2`)**:
  - Assume `3 + 2√5 = a/b` (rational), rearrange to isolate radical: `√5 = (a - 3b)/(2b)`.
  - Since `a, b` are integers (`b ≠ 0`), `(a - 3b)/(2b)` is rational, which contradicts the known fact that `√5` is irrational.

## Chapter 4: Quadratic Equations & Discriminant
A quadratic equation in the variable x is of the form ax² + bx + c = 0, where a, b, c are real numbers and a ≠ 0.
The quadratic formula gives roots x = (-b ± √(b² - 4ac)) / (2a).
The discriminant D = b² - 4ac determines the nature of roots:
- D > 0: two distinct real roots.
- D = 0: two equal real roots.
- D < 0: no real roots.
