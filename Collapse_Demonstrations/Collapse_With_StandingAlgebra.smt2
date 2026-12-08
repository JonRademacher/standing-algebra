(set-logic AUFLIA)

; Collapse attempt against the Standing Algebra core.
; The core's ALRP axiom requires every admissible operation to preserve or
; increase sigma. This existential asks for an admissible operation that
; decreases sigma, so combining this file with the core must be UNSAT.
(assert (exists ((F Operation) (i Agent))
  (and (Admissible F)
       (< (sigma (apply F i))
          (sigma i)))))

(check-sat)
