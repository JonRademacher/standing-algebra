; Encoded theory for the validation case "z3-legitimate-preserves-standing".
;
; Sources transcribed:
;   ALRP            Z3 SMT-LIB/StandingAlgebraCoreSMTLIB.smt2 (axiom block "ALRP")
;   design invariant "Legitimate => Admissible"
;                   Z3 SMT-LIB/StandingAlgebraBasics.smt2 (Derived Property 1)
;
; The final assertion is the NEGATION of the claim under test. `unsat` therefore
; means the encoded theory entails the claim; `sat` would mean it does not.
(set-logic AUFLIA)

(declare-sort Agent 0)
(declare-sort Operation 0)

(declare-fun sigma (Agent) Int)
(declare-fun Apply (Operation Agent) Agent)
(declare-fun Admissible (Operation) Bool)
(declare-fun Legitimate (Operation) Bool)

; ALRP: admissible operations never lower standing
(assert
  (forall ((F Operation) (a Agent))
    (=> (Admissible F)
        (>= (sigma (Apply F a)) (sigma a)))))

; design invariant used by the basics layer
(assert
  (forall ((F Operation))
    (=> (Legitimate F)
        (Admissible F))))

; negation of: every legitimate operation preserves standing
(assert
  (not
    (forall ((F Operation) (a Agent))
      (=> (Legitimate F)
          (>= (sigma (Apply F a)) (sigma a))))))

(check-sat)
