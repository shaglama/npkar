# What npkar found out

npkar is a test of the language it's written in, as its sisters are. This page says what turned up, with the shortest way to see it. The compiler is the one that [tests/tools.toml](../tests/tools.toml) pins.

**No wrong code has turned up so far.** What's here cost time, and may save somebody else's.

## About Nitpick

1. **In an `ensures`, a parameter is what's in it at the end.** A function may assign to its parameters, so a caller's proof learns nothing from `ensures result >= n`. With `ensures result >= old(n)` it does. Nothing is said about the first form, and the function itself is proved either way. It shows only when a caller can't be proved:

   ```
   pub func:inner = int64(int64:n) pure never fails requires (n >= 0i64 && n <= 9i64) ensures result >= n { pass n; };
   pub func:outer = int64(int64:a) pure never fails requires (a >= 0i64 && a <= 9i64) ensures result >= a { pass raw inner(a); };
   ```

   Z3 has an example against `outer`, and none with `old(n)`.
2. **What a function promises isn't known inside of a promise.** With `ensures result < (raw power(old(n)))` and a `power` that promises its exact value, Z3 answers `sat`: the call in the clause is any number to it. The limits have to be written out.
3. **`"\xC7"` is a letter, not a byte**: U+00C7, which has two bytes. The reference says so. For bytes above 7F take numbers.
4. **`error`, `end` and `with` are keywords everywhere**, also as the name of a field or a parameter. The message says so at once.
5. **The kernel's errors have no numbers.** npkcee found it first ([its finding 7](https://github.com/shaglama/npkcee/blob/main/FINDINGS.md)), and `src/io/calls.npk` has its way around it.
6. **A large array on the stack makes `opt` slow.** `uint8[N]:room = [];` becomes `store [N x i8] zeroinitializer`, which LLVM 20 takes apart byte by byte. A program with one such array takes 2 seconds to build at `-O2` for 4,096 bytes, 33 for 16,384, and longer than two minutes for 32,768. A call of `llvm.memset` wouldn't. npkar maps memory for what's larger ([src/io/attributes.npk](../src/io/attributes.npk)).

What fitted well: the borrow checker refused a view of bytes in a `List` that could move, before it was a bug; `failsafe` names what can go wrong, so nothing is forgotten; and checked arithmetic, in a program that lives on lengths from files.

## About NIKOS

1. **It finds no overflow in a Nitpick program, because there is none.** The compiler puts a check in front of every addition, division, shift and index, and stops the program there. For NIKOS that's a program without a fault, whatever its numbers are. A gate that asks for overflow (`-a=sio`), division by zero (`-a=dbz`) or bounds (`-a=boa`) passes with any mistake. [tests/at02_nikos.py](../tests/at02_nikos.py) turns each of these stops into an assertion that fails, works out overflow in wider numbers, and asks whether one can be reached. Then it finds each planted fault.
2. **A loop's index that's also an argument loses its bounds.** In `for (int64:i in 0i64...10i64) { int64:d = raw f(i); field[i] = …; }` NIKOS 2.5.2 warns of `field[i]`. Without the call, or if `i` isn't given to it, it doesn't.

## About GNU ar

Where it damages archives, hangs or misreads them is in [doc 02 §9 of the plan](../roadmap/plan/02-COMMAND-LINE-AND-OPERATIONS-SPEC.md#9-where-npkar-differs-from-gnu-ar-246), each with a case that shows it. None of it has been reported from here.
