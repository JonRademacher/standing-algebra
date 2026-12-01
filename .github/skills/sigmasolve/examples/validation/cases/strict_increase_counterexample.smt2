; Counterexample search for the validation case
; "z3-strict-increase-counterexample".
;
; Source transcribed: ALRP from Z3 SMT-LIB/StandingAlgebraCoreSMTLIB.smt2.
;
; The claim under test is the stronger reading "every admissible operation
; strictly increases standing". The final assertion is its NEGATION, so `sat`
; means the stronger reading fails in the encoded theory and the model is the
; witness; `unsat` would mean it holds.
(set-logic AUFLIA)

(declare-sort Agent 0)
(declare-sort Operation 0)

(declare-fun sigma (Agent) Int)
(declare-fun Apply (Operation Agent) Agent)
(declare-fun Admissible (Operation) Bool)

; ALRP: admissible operations never lower standing
(assert
  (forall ((F Operation) (a Agent))
    (=> (Admissible F)
        (>= (sigma (Apply F a)) (sigma a)))))

; negation of: every admissible operation strictly increases standing
(assert
  (not
    (forall ((F Operation) (a Agent))
      (=> (Admissible F)
          (> (sigma (Apply F a)) (sigma a))))))

(check-sat)
(get-model)
