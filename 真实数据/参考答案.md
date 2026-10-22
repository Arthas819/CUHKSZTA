# AIE6001_L02 (Fall 2026) — Assignment 1

## Worked Solutions and Detailed Grading Criteria

Audience: Instructor and teaching assistants.

Source assignment: Assignment_1_AIE6001_Fall2026.pdf, PDF pages 1–2.

Scope: All four questions and every subpart, using the definitions and numerical data in this uploaded assignment. The solutions are derived below; the within-question scoring breakdowns and partial-credit rules are proposed grading criteria, not additional rules printed in the handout.

## Scoring overview

The printed allocations add to 110 available points. The handout caps the recorded grade at 100; it does not identify a particular question or subpart as the bonus component. Preserve all printed allocations, add the raw marks, and apply the cap only at the end.

Question or subpart
Topic
Available points

Question 1
Chain rule: weighted, shifted quadratic inside a square root
30

Question 2(1)
Dimensions of scalar and vector expressions
8

Question 2(2)
Derivatives with respect to $x$, $a$, and $b$
12

Question 3(i)
Gradient of the double-sum function
20

Question 3(ii)
Gradient of the empirical risk
20

Question 4(1)
Span of three vectors
4

Question 4(2)
Column space
4

Question 4(3)
Null space
4

Question 4(4)
Polynomial span
4

Question 4(5)
Trigonometric-function span
4

Raw total

110

$$
\boxed{\text{Recorded grade}=\min{\text{raw total},100}.}
$$

For example, a raw total of 96 is recorded as 96, while a raw total of 104 is recorded as 100. Do not multiply the raw total by $100/110$.

### Grading conventions

Equivalent solutions. Accept any mathematically equivalent expression or valid method. A compact derivation can earn full credit; students need not reproduce the wording, intermediate notation, or optional checks in this key. A basis need not be the particular basis displayed here.

Vector orientation. Solutions below use column gradients. Accept a consistently stated row-Jacobian convention and the corresponding transposes. Deduct only for genuinely incompatible dimensions or an ambiguous expression that changes the mathematical meaning.

Partial credit and propagated errors. Award points for the mathematical ideas actually demonstrated. For an isolated arithmetic, sign, or coefficient error, deduct at its first occurrence and give appropriate credit for correct subsequent work using that intermediate result; annotate such awards as CF (carried forward). Do not repeatedly deduct for the same propagated error. A substantive replacement of the stated function by a different function is not merely an arithmetic error: correct remaining techniques can receive method credit, but the incorrect model does not earn the intended result marks.

Evidence required. Questions 1 and 2(2) ask students to derive their answers; look for a chain-rule step, component calculation, or equivalent differentiation argument. Question 3 asks students to compute the gradients: a correct, unambiguous general gradient is sufficient, and a short computation must not be penalized for brevity. The Question 3 breakdowns primarily guide partial credit when an answer is incomplete or incorrect. Question 4 explicitly requests a brief justification; a correct dimension alone earns 1 of 4 points in that subpart.

Bounds on marks. Each criterion and subpart is bounded below by zero and above by its stated allocation. Common-error examples below explain the rubric; they are not additional deductions to stack on top of criterion-level losses. Half-points may be used consistently for partially correct work.

### Source-specific notation cautions

The symbol $\phi$ has different local definitions in Questions 2 and 3. In Question 2, it is softplus. In Question 3, it is the componentwise product $\phi_j(x_j,\xi_j)=x_j\xi_j$. Do not carry the softplus definition into Question 3.

In Question 3, the printed function is the double sum $\sum_i\sum_j x_i x_j$, not $\sum_i x_i^2$. The heading “Chain Rule for Neural Networks” is retained below, but the requested calculations are exactly the two gradients stated in this version. There is no programming subpart in the uploaded assignment.

## 1. Question 1 — Chain Rule (30 points)

Assignment reference: PDF page 1, Question 1.

### Problem

For fixed $\mu\in\mathbb R^d$ and $\alpha_i>0$, define

$$
q(x)=f(g(x)),\qquad
g(x)=\sum_{i=1}^d\alpha_i(x_i-\mu_i)^2,
\qquad f(s)=\sqrt{1+s}.
$$

Find $\partial q(x)/\partial x_j$ for each $j$ and express the complete gradient in vector form.

### Worked solution

The derivative of the outer function is

$$
f'(s)=\frac{1}{2\sqrt{1+s}}.
$$

When differentiating $g$ with respect to $x_j$, the terms indexed by $i\ne j$ are constant. Thus

$$
\frac{\partial g(x)}{\partial x_j}
=2\alpha_j(x_j-\mu_j).
$$

The chain rule gives

$$
\begin{aligned}
\frac{\partial q(x)}{\partial x_j}
&=f'(g(x))\frac{\partial g(x)}{\partial x_j}\
&=\frac{1}{2\sqrt{1+g(x)}}\,2\alpha_j(x_j-\mu_j)\
&=\frac{\alpha_j(x_j-\mu_j)}
{\sqrt{1+\sum_{i=1}^d\alpha_i(x_i-\mu_i)^2}}.
\end{aligned}
$$

Let $D_\alpha=\operatorname{diag}(\alpha_1,\ldots,\alpha_d)$. Since $g(x)=(x-\mu)^\top D_\alpha(x-\mu)$, the vector answer is

$$
\boxed{
\nabla q(x)=
\frac{D_\alpha(x-\mu)}
{\sqrt{1+(x-\mu)^\top D_\alpha(x-\mu)}}
\in\mathbb R^d.
}
$$

Equivalently,

$$
\nabla q(x)=
\frac{1}{\sqrt{1+g(x)}}
\begin{pmatrix}
\alpha_1(x_1-\mu_1)\
\vdots\
\alpha_d(x_d-\mu_d)
\end{pmatrix}.
$$

Optional check, not an additional requirement. Because $g(x)\ge0$, the denominator is positive for every $x\in\mathbb R^d$. In particular, $\nabla q(\mu)=0$.

### Detailed grading criteria

Criterion
Points
Full-credit evidence
Partial-credit guidance

Q1-A: Outer derivative
4
Correctly obtains $f'(s)=1/(2\sqrt{1+s})$.
Typically 2 points for the correct power-rule structure with one coefficient or exponent error.

Q1-B: Inner derivative
6
Obtains $\partial g/\partial x_j=2\alpha_j(x_j-\mu_j)$, or equivalently $\nabla g=2D_\alpha(x-\mu)$.
Typically 3 points when the coordinate dependence is correct but one factor, weight, or shift is incorrect.

Q1-C: Chain-rule assembly
6
Applies $\partial q/\partial x_j=f'(g(x))\partial g/\partial x_j$, or its vector equivalent, evaluating the outer derivative at $g(x)$.
Award 3 points for a recognizable correct chain-rule structure that is not correctly evaluated or completed. Apply CF to an earlier local error.

Q1-D: Coordinate answer
6
Gives the correct expression for an arbitrary $j$, or explicitly displays all gradient entries with the same meaning.
Typically 3 points for the correct scalar structure with one new algebraic error. Do not repeat a deduction already made in Q1-A or Q1-B.

Q1-E: Vector answer
8
Writes a correct $d$-vector using a diagonal matrix, an entrywise product, or an explicit column of components.
Award up to 4 points for a recognizable vector construction with a new substantive defect. A scalar expression merely relabelled as a vector is insufficient.

Total
30

A derivation using $q(x)=\sqrt{1+(x-\mu)^\top D_\alpha(x-\mu)}$ directly can earn all method points. It need not state separate scalar formulas for $f'$ and $g'$ when their roles are evident in the calculation. A fully specified vector of components also satisfies the request for coordinate derivatives.

Common errors. Forgetting the outer derivative is a chain-rule error, not just a simplification error. Differentiating the shift with the wrong sign or losing a factor of two should be penalized once at its source. Giving only the indexed scalar formula does not satisfy the separate request to write the complete gradient in vector form.

Final-answer-only guidance. When both correct final forms appear without any differentiation work, award Q1-D and Q1-E only: up to 14/30. An intermediate chain-rule line with the correctly substituted factors is enough to demonstrate the method; a lengthy explanation is unnecessary.

## 2. Question 2 — Chain Rule with Vector Inputs (20 points)

Assignment reference: PDF page 1, Question 2.

### Problem and notation

The scalar-valued function is

$$
q(x;a,b)=b\phi(a^\top x)+a^\top\phi(x),
\qquad x,a\in\mathbb R^d,\quad b\in\mathbb R,
$$

where $\phi(t)=\log(1+e^t)$ acts componentwise on vectors. Throughout this question, define

$$
z=a^\top x,\qquad
s(t)=\phi'(t)=\frac{e^t}{1+e^t}=\frac{1}{1+e^{-t}},
$$

and let $s(x)$ denote componentwise application. The symbol $\odot$ denotes the entrywise product of two vectors.

### 2.1 Question 2(1) — Dimensions (8 points)

本题所在问题的定义与记号：

Assignment reference: PDF page 1, Question 2.
### Problem and notation
The scalar-valued function is
$$
q(x;a,b)=b\phi(a^\top x)+a^\top\phi(x),
\qquad x,a\in\mathbb R^d,\quad b\in\mathbb R,
$$
where $\phi(t)=\log(1+e^t)$ acts componentwise on vectors. Throughout this question, define
$$
z=a^\top x,\qquad
s(t)=\phi'(t)=\frac{e^t}{1+e^t}=\frac{1}{1+e^{-t}},
$$
and let $s(x)$ denote componentwise application. The symbol $\odot$ denotes the entrywise product of two vectors.


Since $\phi$ acts componentwise,

$$
\phi(x)=
\begin{pmatrix}
\log(1+e^{x_1})\
\vdots\
\log(1+e^{x_d})
\end{pmatrix}
\in\mathbb R^d.
$$

The inner product $a^\top x$ is scalar, so applying $\phi$ to it also produces a scalar. The second term $a^\top\phi(x)$ is scalar as well. Therefore:

Expression
Dimension or shape
Points

$\phi(x)$
$d$-dimensional vector; $d\times1$ under the column convention
2

$a^\top x$
Scalar; $1\times1$
2

$\phi(a^\top x)$
Scalar; $1\times1$
2

$q(x;a,b)$
Scalar; $1\times1$
2

Total

8

Grading guidance. “A vector in $\mathbb R^d$” and “a scalar in $\mathbb R$” are sufficient. No derivation is required for these dimension answers. Award each entry independently; do not propagate a wrong dimension from one entry to every later entry.

### 2.2 Question 2(2) — Derivatives (12 points)

本题所在问题的定义与记号：

Assignment reference: PDF page 1, Question 2.
### Problem and notation
The scalar-valued function is
$$
q(x;a,b)=b\phi(a^\top x)+a^\top\phi(x),
\qquad x,a\in\mathbb R^d,\quad b\in\mathbb R,
$$
where $\phi(t)=\log(1+e^t)$ acts componentwise on vectors. Throughout this question, define
$$
z=a^\top x,\qquad
s(t)=\phi'(t)=\frac{e^t}{1+e^t}=\frac{1}{1+e^{-t}},
$$
and let $s(x)$ denote componentwise application. The symbol $\odot$ denotes the entrywise product of two vectors.


#### Derivative with respect to $x$

Hold $a$ and $b$ fixed. The first term depends on $x$ through $z=a^\top x$, so

$$
\nabla_x\bigl[b\phi(a^\top x)\bigr]
=b\phi'(a^\top x)a=b\,s(z)a.
$$

For the second term, write

$$
a^\top\phi(x)=\sum_{j=1}^d a_j\phi(x_j).
$$

Its $j$th partial derivative is $a_j\phi'(x_j)$, giving

$$
\boxed{\nabla_xq(x;a,b)=b\,s(a^\top x)a+a\odot s(x).}
$$

In coordinates,

$$
\frac{\partial q}{\partial x_j}
=b\,s(a^\top x)a_j+a_j s(x_j).
$$

#### Derivative with respect to $a$

Hold $x$ and $b$ fixed. Because $\nabla_a(a^\top x)=x$,

$$
\nabla_a\bigl[b\phi(a^\top x)\bigr]
=b\phi'(a^\top x)x=b\,s(z)x.
$$

The vector $\phi(x)$ is constant with respect to $a$, so

$$
\nabla_a\bigl[a^\top\phi(x)\bigr]=\phi(x).
$$

Thus

$$
\boxed{\nabla_aq(x;a,b)=b\,s(a^\top x)x+\phi(x).}
$$

In coordinates,

$$
\frac{\partial q}{\partial a_j}
=b\,s(a^\top x)x_j+\phi(x_j).
$$

The additive $\phi(x)$ term is essential: the same parameter vector $a$ appears in both summands.

#### Derivative with respect to $b$

Only the first term depends on $b$, and it is linear in $b$. Hence

$$
\boxed{\frac{\partial q(x;a,b)}{\partial b}
=\phi(a^\top x)=\log(1+e^{a^\top x}).}
$$

The derivatives with respect to $x$ and $a$ are $d$-vectors, while the derivative with respect to $b$ is scalar.

### Detailed grading criteria for Question 2(2)

Criterion
Points
Full-credit evidence
Partial-credit guidance

Q2-B1: Softplus differentiation / chain-rule setup
2
Uses the correct softplus derivative and evaluates scalar and componentwise derivatives at the appropriate inputs. A correct intermediate expression in $\phi'$ is acceptable.
Award 1 point for an appropriate differentiation setup with an incorrect explicit formula for $\phi'$. Do not separately penalize every later use of the same derivative error.

Q2-B2: First contribution to $\nabla_xq$
2
Gives $b\,s(a^\top x)a$, or $b\phi'(a^\top x)a$.
Award 1 point for the correct chain-rule dependence with one missing scalar factor.

Q2-B3: Second contribution to $\nabla_xq$
2
Gives $a\odot s(x)$, or $\operatorname{diag}(\phi'(x))a$.
Award 1 point for recognizing the componentwise derivative but assembling it incorrectly.

Q2-B4: First contribution to $\nabla_aq$
2
Gives $b\,s(a^\top x)x$, or $b\phi'(a^\top x)x$.
Award 1 point for a correct chain-rule structure with one missing factor.

Q2-B5: Second contribution to $\nabla_aq$
2
Gives $\phi(x)$, recognizing that this summand is linear in $a$.
Award 1 point for recognizing the direct dependence on $a$ but not obtaining the correct coefficient vector.

Q2-B6: Derivative with respect to $b$
2
Gives $\phi(a^\top x)$.
Award 1 point for identifying that only the first summand contributes but leaving an erroneous factor of $b$.

Total
12

The contribution rows require the terms to be included in the corresponding complete gradient; a term computed correctly and then explicitly discarded does not count as a correct final contribution. Intermediate termwise calculations can still earn partial credit.

Accepted alternatives. Fully expanded exponential expressions are equivalent to the $s$ notation. Expressions written in $\phi'$ can earn full credit: the assignment does not separately require students to introduce the sigmoid or display its exponential formula. Award Q2-B1 when their chain-rule calculation clearly uses $\phi'$ as the scalar or componentwise derivative of the given softplus function. Do not require both coordinate and vector derivations; either clear, dimensionally consistent approach suffices.

Common errors and scoring consequences. Omitting $a\odot s(x)$ loses Q2-B3, not the entire $x$ gradient. Omitting $\phi(x)$ from the $a$ gradient loses Q2-B5. Replacing that term by $a\odot s(x)$ incorrectly differentiates with respect to $x$ rather than $a$. The derivative with respect to $b$ is softplus itself, not its derivative.

Final-answer-only guidance. Correct final gradients with no differentiation evidence can earn the ten contribution/result points Q2-B2–B6. A short termwise chain-rule expression earns the remaining setup points; it need not use the expanded exponential formula.

Optional check. At $b=0$, the function reduces to $a^\top\phi(x)$, so the $x$ and $a$ gradients must reduce to $a\odot s(x)$ and $\phi(x)$, respectively. This quickly detects a missing second-summand contribution.

## 3. Question 3 — Chain Rule for Neural Networks (40 points)

Assignment reference: PDF pages 1–2, Question 3. The heading is reproduced from the assignment.

### Definitions used in this question

The data vectors $\xi^{(1)},\ldots,\xi^{(n)}\in\mathbb R^d$ are held fixed when differentiating with respect to $x$. Here the locally defined mapping is

$$
\phi(x,\xi)=x\odot\xi,
\qquad \phi_j(x_j,\xi_j)=x_j\xi_j.
$$

The scalar function and empirical risk are

$$
f(x)=\sum_{i=1}^d\sum_{j=1}^d x_i x_j,
\qquad
R(x)=\frac1n\sum_{i=1}^n f\bigl(\phi(x,\xi^{(i)})\bigr).
$$

Let $\mathbf1\in\mathbb R^d$ be the all-ones vector.

### 3.1 Question 3(i) — Gradient of $f$ (20 points)

本题所在问题的定义与记号：

Assignment reference: PDF pages 1–2, Question 3. The heading is reproduced from the assignment.
### Definitions used in this question
The data vectors $\xi^{(1)},\ldots,\xi^{(n)}\in\mathbb R^d$ are held fixed when differentiating with respect to $x$. Here the locally defined mapping is
$$
\phi(x,\xi)=x\odot\xi,
\qquad \phi_j(x_j,\xi_j)=x_j\xi_j.
$$
The scalar function and empirical risk are
$$
f(x)=\sum_{i=1}^d\sum_{j=1}^d x_i x_j,
\qquad
R(x)=\frac1n\sum_{i=1}^n f\bigl(\phi(x,\xi^{(i)})\bigr).
$$
Let $\mathbf1\in\mathbb R^d$ be the all-ones vector.


The double sum factorizes as

$$
f(x)=\left(\sum_{i=1}^d x_i\right)
     \left(\sum_{j=1}^d x_j\right)
=(\mathbf1^\top x)^2.
$$

Thus, for every $k=1,\ldots,d$,

$$
\frac{\partial f(x)}{\partial x_k}
=2(\mathbf1^\top x)\frac{\partial(\mathbf1^\top x)}{\partial x_k}
=2\sum_{j=1}^d x_j.
$$

Every coordinate of the gradient is the same scalar. Therefore

$$
\boxed{
\nabla f(x)=2(\mathbf1^\top x)\mathbf1
=2\mathbf1\mathbf1^\top x.
}
$$

#### Alternative: differentiate the double sum directly

Using the Kronecker delta $\delta_{ik}$, which equals one if $i=k$ and zero otherwise,

$$
\begin{aligned}
\frac{\partial f(x)}{\partial x_k}
&=\sum_{i=1}^d\sum_{j=1}^d
\left(\delta_{ik}x_j+x_i\delta_{jk}\right)\
&=\sum_{j=1}^d x_j+\sum_{i=1}^d x_i\
&=2\sum_{j=1}^d x_j.
\end{aligned}
$$

The two product-rule contributions correctly account for the diagonal term $x_k^2$ as well as the off-diagonal terms. No additional correction for the diagonal is needed.

### Detailed grading criteria for Question 3(i)

Criterion
Points
Full-credit evidence
Partial-credit guidance

Q3-A1: Interpret the double sum
4
Identifies $f(x)=(\sum_jx_j)^2=x^\top\mathbf1\mathbf1^\top x$, or sets up direct differentiation of the full double sum.
Award 2 points for recognizing that cross terms matter but not completing the correct representation. No credit here for replacing the function by $\sum_jx_j^2$.

Q3-A2: Differentiate correctly
8
Obtains $\partial f/\partial x_k=2\sum_jx_j$ by the square/chain rule, the two product-rule contributions, or the quadratic-form rule.
In the direct approach, allocate 4 points to each product-rule contribution. In another approach, award comparable credit for the corresponding correct steps.

Q3-A3: Complete gradient
8
Gives the correct $d$-vector $2(\mathbf1^\top x)\mathbf1$, $2\mathbf1\mathbf1^\top x$, or an explicit equivalent vector.
Award up to 4 points for a correct scalar derivative not assembled into a complete gradient, or a partly correct vector construction. Apply CF for an earlier isolated coefficient error.

Total
20

As noted in the general guidance, a correct unambiguous general vector formula is sufficient for this “compute” subpart. Use the breakdown to assess incomplete or incorrect work, not to demand a particular proof format.

Common error. The answer $2x$ differentiates $\sum_jx_j^2$, not the function in the assignment. To see the distinction, take $d=2$ and $x=(1,-1)^\top$. The correct gradient is zero because the coordinate sum is zero, whereas $2x$ is not zero.

### 3.2 Question 3(ii) — Gradient of $R$ (20 points)

本题所在问题的定义与记号：

Assignment reference: PDF pages 1–2, Question 3. The heading is reproduced from the assignment.
### Definitions used in this question
The data vectors $\xi^{(1)},\ldots,\xi^{(n)}\in\mathbb R^d$ are held fixed when differentiating with respect to $x$. Here the locally defined mapping is
$$
\phi(x,\xi)=x\odot\xi,
\qquad \phi_j(x_j,\xi_j)=x_j\xi_j.
$$
The scalar function and empirical risk are
$$
f(x)=\sum_{i=1}^d\sum_{j=1}^d x_i x_j,
\qquad
R(x)=\frac1n\sum_{i=1}^n f\bigl(\phi(x,\xi^{(i)})\bigr).
$$
Let $\mathbf1\in\mathbb R^d$ be the all-ones vector.


#### Method 1: simplify the composed function first

For each sample $i$,

$$
\begin{aligned}
f\bigl(\phi(x,\xi^{(i)})\bigr)
&=\left(\sum_{j=1}^d x_j\xi_j^{(i)}\right)^2\
&=\left((\xi^{(i)})^\top x\right)^2.
\end{aligned}
$$

Consequently,

$$
R(x)=\frac1n\sum_{i=1}^n\left((\xi^{(i)})^\top x\right)^2.
$$

Differentiating each sample contribution gives

$$
\nabla_x\left((\xi^{(i)})^\top x\right)^2
=2\left((\xi^{(i)})^\top x\right)\xi^{(i)}.
$$

Taking the gradient of the finite average yields

$$
\boxed{
\nabla R(x)=\frac2n\sum_{i=1}^n
\left((\xi^{(i)})^\top x\right)\xi^{(i)}.
}
$$

Equivalently, for $j=1,\ldots,d$,

$$
\frac{\partial R(x)}{\partial x_j}
=\frac2n\sum_{i=1}^n\xi_j^{(i)}
\left(\sum_{k=1}^d x_k\xi_k^{(i)}\right).
$$

#### Method 2: apply the vector chain rule explicitly

Set

$$
D_i=\operatorname{diag}(\xi_1^{(i)},\ldots,\xi_d^{(i)}).
$$

Then $\phi(x,\xi^{(i)})=D_i x$ and its Jacobian with respect to $x$ is $D_i$. Using the answer from part (i),

$$
\begin{aligned}
\nabla_x f(D_i x)
&=D_i^\top\nabla f(D_i x)\
&=2D_i^\top\mathbf1\mathbf1^\top D_i x\
&=2\xi^{(i)}(\xi^{(i)})^\top x.
\end{aligned}
$$

Averaging again gives the boxed answer.

#### Equivalent matrix form

Define the $n\times d$ data matrix with one sample in each row:

$$
X=\begin{pmatrix}
(\xi^{(1)})^\top\
\vdots\
(\xi^{(n)})^\top
\end{pmatrix}.
$$

Then

$$
R(x)=\frac1n\lVert Xx\rVert_2^2,
\qquad
\boxed{\nabla R(x)=\frac2nX^\top Xx.}
$$

Alternatively, if $C=\frac1n\sum_i\xi^{(i)}(\xi^{(i)})^\top$, then $\nabla R(x)=2Cx$. This $C$ is an uncentered second-moment matrix; it is not automatically a centered covariance matrix. No assumptions about independence, distributions, or zero means are needed for the finite-sum calculation.

### Detailed grading criteria for Question 3(ii)

Criterion
Points
Full-credit evidence
Partial-credit guidance

Q3-B1: Feature map / composed loss
4
Correctly identifies $\phi(x,\xi^{(i)})=D_i x$ with Jacobian $D_i$, or simplifies the composed loss to $((\xi^{(i)})^\top x)^2$.
Award 2 points for a correct componentwise-product interpretation with an incomplete Jacobian or composition.

Q3-B2: Sample-level differentiation
4
Correctly differentiates the sample loss, using the inner derivative $\xi^{(i)}$ or the Jacobian-transpose chain rule.
Award 2 points for a valid chain-rule setup that is not completed. A previously incorrect result for $\nabla f$ can still support appropriate method credit here.

Q3-B3: Differentiate the average
4
Uses linearity over the $n$ samples and preserves $1/n$.
Allocate 2 points for summing sample gradients and 2 points for the normalization. Missing $1/n$ is deducted here only when the rest is correct.

Q3-B4: Final risk gradient
8
Gives $\frac2n\sum_i((\xi^{(i)})^\top x)\xi^{(i)}$, or a dimensionally consistent equivalent matrix or component form.
Award up to 4 points for an expression retaining the correct samplewise quadratic structure but with a new substantive assembly error. Apply CF to an isolated earlier arithmetic/coefficient error.

Total
20

Students need only one valid method. A correctly defined data-matrix formula earns full credit without also introducing each $D_i$ or writing every coordinate.

Common errors. Do not multiply by a softplus derivative: $\phi$ in this question is multiplication by the sample coordinates. The final gradient must include the vector $\xi^{(i)}$ from differentiating the inner product. The average of the squared inner products is generally different from the square of the averaged inner product; replacing the former by the latter changes the objective. A formula such as $\frac2n\sum_i x\odot(\xi^{(i)})^{\odot2}$ omits the cross-coordinate terms in the stated double sum.

Carried-forward distinction. A missing factor of two in part (i), propagated through an otherwise correct calculation in part (ii), should not be penalized a second time. Replacing the double-sum loss by a squared Euclidean norm is a more substantial error. In that case, still credit a correct feature Jacobian, chain-rule technique, and averaging step when shown, but do not award Q3-B4 for the gradient of the wrong objective.

Optional numerical check. For $n=1$, $\xi^{(1)}=(1,2)^\top$, and $x=(3,-1)^\top$, the composed loss is $(3-2)^2=1$ and the gradient is $(2,4)^\top$.

## 4. Question 4 — Dimension (20 points)

Assignment reference: PDF page 2, Question 4. Each of the five subparts is worth 4 points and requires a brief justification.

### 4.1 Question 4(1) — Span of three vectors (4 points)

本题所在问题的定义与记号：

Assignment reference: PDF page 2, Question 4. Each of the five subparts is worth 4 points and requires a brief justification.


Let

$$
v_1=\begin{pmatrix}1\2\-1\end{pmatrix},\qquad
v_2=\begin{pmatrix}2\-1\3\end{pmatrix},\qquad
v_3=\begin{pmatrix}4\3\1\end{pmatrix}.
$$

The third vector satisfies

$$
v_3=2v_1+v_2.
$$

Thus the three-vector span equals $\operatorname{span}{v_1,v_2}$. The first two vectors are linearly independent: for example, the minor formed from their first two coordinates is

$$
\det\begin{pmatrix}1&2\2&-1\end{pmatrix}=-5\ne0.
$$

Therefore

$$
\boxed{\dim\operatorname{span}{v_1,v_2,v_3}=2.}
$$

One basis is ${v_1,v_2}$. Alternatively,

$$
\operatorname{rref}\begin{pmatrix}
1&2&4\2&-1&3\-1&3&1

# \end{pmatrix}

\begin{pmatrix}
1&0&2\0&1&1\0&0&0
\end{pmatrix}.
$$

Criterion
Points
Evidence

Q4-1A: Upper bound / dependence
1
Shows $v_3=2v_1+v_2$, or another correct argument that the rank is at most 2.

Q4-1B: Lower bound / independence
2
Establishes two independent vectors through a nonzero minor, nonproportionality of two nonzero vectors, or a valid two-pivot calculation.

Q4-1C: Dimension
1
Concludes dimension 2.

Total
4

A valid row reduction with two pivots supplies both bounds and earns all three justification points. Showing only that all three vectors are dependent does not rule out dimension 1.

### 4.2 Question 4(2) — Column space (4 points)

本题所在问题的定义与记号：

Assignment reference: PDF page 2, Question 4. Each of the five subparts is worth 4 points and requires a brief justification.


The given matrix is

$$
A=\begin{pmatrix}
1&0&2&1\
2&1&5&3\
0&1&1&2
\end{pmatrix}.
$$

The dimension of $\operatorname{col}(A)$ is $\operatorname{rank}(A)$. Row reduction gives

$$
\begin{pmatrix}
1&0&2&1\2&1&5&3\0&1&1&2
\end{pmatrix}
\xrightarrow{R_2\leftarrow R_2-2R_1}
\begin{pmatrix}
1&0&2&1\0&1&1&1\0&1&1&2
\end{pmatrix}
\xrightarrow{R_3\leftarrow R_3-R_2}
\begin{pmatrix}
1&0&2&1\0&1&1&1\0&0&0&1
\end{pmatrix}.
$$

There are three pivots. Hence

$$
\boxed{\dim\operatorname{col}(A)=3.}
$$

The pivot columns are columns 1, 2, and 4. A basis taken from the original matrix is

$$
\left{
\begin{pmatrix}1\2\0\end{pmatrix},
\begin{pmatrix}0\1\1\end{pmatrix},
\begin{pmatrix}1\3\2\end{pmatrix}
\right}.
$$

An equally short proof uses the minor consisting of those three columns:

$$
\det\begin{pmatrix}
1&0&1\2&1&3\0&1&2
\end{pmatrix}=1\ne0.
$$

Since $A$ has only three rows, this already proves rank 3.

Criterion
Points
Evidence

Q4-2A: Identify the relevant quantity
1
Uses $\dim\operatorname{col}(A)=\operatorname{rank}(A)$, explicitly or through a valid pivot/basis argument.

Q4-2B: Determine the rank
2
Produces three valid pivots, a nonzero $3\times3$ minor, or three independent columns. Award 1 point for relevant correct progress that does not establish rank 3.

Q4-2C: Dimension
1
Concludes dimension 3.

Total
4

Common error. Column 3 does equal twice column 1 plus column 2, but this does not imply rank 2: column 4 adds a third independent direction. “There are three rows” gives only an upper bound, not a proof of rank 3.

### 4.3 Question 4(3) — Null space (4 points)

本题所在问题的定义与记号：

Assignment reference: PDF page 2, Question 4. Each of the five subparts is worth 4 points and requires a brief justification.


The matrix is

$$
B=\begin{pmatrix}
1&2&-1&0\
0&1&3&1\
2&5&1&1
\end{pmatrix}.
$$

Its third row is twice its first row plus its second row. The first two rows are independent, so $\operatorname{rank}(B)=2$. Since $B$ has four columns, rank–nullity gives

$$
\boxed{\dim\mathcal N(B)=4-2=2.}
$$

For an explicit basis, the reduced system is

$$
\operatorname{rref}(B)=
\begin{pmatrix}
1&0&-7&-2\
0&1&3&1\
0&0&0&0
\end{pmatrix}.
$$

Set $v_3=s$ and $v_4=t$. Then $v_1=7s+2t$ and $v_2=-3s-t$, so

$$
\mathcal N(B)=
\left{
s\begin{pmatrix}7\-3\1\0\end{pmatrix}
+t\begin{pmatrix}2\-1\0\1\end{pmatrix}
:s,t\in\mathbb R
\right}.
$$

These two displayed vectors are independent, confirming the dimension.

Criterion
Points
Evidence

Q4-3A: Establish rank or free variables
2
Shows rank 2 using dependence plus independence, a valid two-pivot reduction, or an equivalent complete solution of the homogeneous system.

Q4-3B: Apply rank–nullity
1
Uses the four-dimensional domain: $4-\operatorname{rank}(B)$, or correctly identifies two free variables.

Q4-3C: Dimension
1
Concludes dimension 2.

Total
4

A complete null-space parametrization with two independent basis vectors earns full justification credit without separately naming rank–nullity. Merely exhibiting two independent null vectors proves a lower bound; the student must also show they span the null space or otherwise establish the upper bound.

Common error. Subtracting the rank from the number of rows gives $3-2=1$, which is not the nullity. A solution that correctly proves rank 2 but makes this mistake earns 2/4: Q4-3A only.

### 4.4 Question 4(4) — Polynomial span (4 points)

本题所在问题的定义与记号：

Assignment reference: PDF page 2, Question 4. Each of the five subparts is worth 4 points and requires a brief justification.


Write

$$
p_1(t)=(t-1)^2,\quad p_2(t)=(t+1)^2,\quad
p_3(t)=t^2+1,\quad p_4(t)=t^3-t.
$$

Since

$$
p_1(t)+p_2(t)=2(t^2+1)=2p_3(t),
$$

$p_3$ is redundant and the span is generated by $p_1,p_2,p_4$.

To verify their independence, suppose

$$
a(t-1)^2+b(t+1)^2+c(t^3-t)\equiv0.
$$

Expanding and comparing coefficients gives

$$
ct^3+(a+b)t^2+(-2a+2b-c)t+(a+b)\equiv0.
$$

The cubic coefficient gives $c=0$. The quadratic and linear coefficients then give $a+b=0$ and $-2a+2b=0$, hence $a=b=0$. Therefore

$$
\boxed{\dim\operatorname{span}{(t-1)^2,(t+1)^2,t^2+1,t^3-t}=3.}
$$

A basis is ${(t-1)^2,(t+1)^2,t^3-t}$. Another valid basis is ${t,t^2+1,t^3-t}$, since $p_2-p_1=4t$.

Criterion
Points
Evidence

Q4-4A: Redundant polynomial / upper bound
1
Shows $p_3=(p_1+p_2)/2$, or an equivalent coefficient-matrix dependence.

Q4-4B: Independence / lower bound
2
Establishes three independent polynomials using coefficient comparison, a valid rank calculation, or independence of the two quadratics followed by the nonzero cubic term.

Q4-4C: Dimension
1
Concludes dimension 3.

Total
4

Common errors. Four listed polynomials do not necessarily have a four-dimensional span. Showing a dependence gives only an upper bound of 3; an independence argument is still needed. Likewise, being contained in the space of polynomials of degree at most 3 does not imply equality with that four-dimensional space.

### 4.5 Question 4(5) — Trigonometric-function span (4 points)

本题所在问题的定义与记号：

Assignment reference: PDF page 2, Question 4. Each of the five subparts is worth 4 points and requires a brief justification.


Consider

$$
W=\operatorname{span}{\sin^2t,\cos^2t,\sin(2t)}
\subset C[-\pi,\pi].
$$

Suppose a linear combination is the zero function:

$$
a\sin^2t+b\cos^2t+c\sin(2t)=0
\qquad\text{for every }t\in[-\pi,\pi].
$$

Evaluate this identity at three points in the interval:

$$
\begin{array}{c|c}
t & \text{consequence}\\hline
0 & b=0\
\pi/2 & a=0\
\pi/4 & (a+b)/2+c=0
\end{array}
$$

With $a=b=0$, the last equation gives $c=0$. Thus the three functions are linearly independent, and

$$
\boxed{\dim W=3.}
$$

Equivalently, the identities

$$
\sin^2t=\frac{1-\cos(2t)}2,\qquad
\cos^2t=\frac{1+\cos(2t)}2
$$

show that $W=\operatorname{span}{1,\cos(2t),\sin(2t)}$, which also has dimension 3.

Important distinction. The identity $\sin^2t+\cos^2t=1$ is not a nontrivial zero linear combination of the three listed functions. It shows that the constant function 1 belongs to their span. It does not make the original three functions dependent.

Criterion
Points
Evidence

Q4-5A: Set up a function-level independence test
1
Considers a linear combination equal to zero for every $t$, or identifies an equivalent basis through a valid trigonometric transformation.

Q4-5B: Establish independence
2
Forces all coefficients to zero using suitable evaluations, coefficient comparison in an equivalent trigonometric basis, or a valid orthogonality argument. Award 1 point for useful progress that does not finish the argument.

Q4-5C: Dimension
1
Concludes dimension 3.

Total
4

Checking that the functions are pairwise nonproportional is not enough to prove that all three are independent. A conclusion of dimension 2 based only on $\sin^2t+\cos^2t=1$ receives 0/4 under this rubric; other valid reasoning in the same response should still be assessed for partial credit.

### Question 4 quick answer key

$$
\boxed{\text{Dimensions in order: }2,\ 3,\ 2,\ 3,\ 3.}
$$

For each subpart, award 1/4 for a correct dimension without a supporting argument. Do not require both a basis and row reduction when one valid justification already establishes the dimension.

## Grader checklist and score record

Before finalizing a script, check that the solution uses the current uploaded assignment, especially its revised Question 3. Confirm that $\phi$ is interpreted locally, both appearances of $a$ are differentiated in Question 2, the cross terms are retained in Question 3, and the averaging factor $1/n$ is present in $\nabla R$.

For Question 4, look for evidence establishing the claimed dimension, not merely a dependence relation or an ambient-space upper bound. Accept different correct bases and valid alternative methods.

Record deductions by criterion and mark carried-forward credit explicitly. Add all raw marks before applying the overall cap.

Item
Maximum
Awarded
Brief reason for lost points / CF note

Question 1
30

Question 2(1)
8

Question 2(2)
12

Question 3(i)
20

Question 3(ii)
20

Question 4(1)
4

Question 4(2)
4

Question 4(3)
4

Question 4(4)
4

Question 4(5)
4

Raw total
110

Recorded grade
100

$\min{\text{raw total},100}$

### Individual work and AI-use policy

The assignment permits AI as a reference for concepts and understanding, but requires independent solutions written by the student and prohibits entirely or substantially AI-generated submissions, including copied or lightly edited ones. Students are responsible for their work and must be able to explain it. This rule is stated on PDF page 1.

The handout does not specify a numerical penalty or an investigation procedure. Accordingly, this proposed mathematical rubric introduces no automatic AI-related deduction. Refer concerns to the instructor for separate consideration; do not treat polished writing, a correct answer, or similarity to a standard mathematical solution alone as proof of prohibited AI use.

End of instructor solution and grading guide.
