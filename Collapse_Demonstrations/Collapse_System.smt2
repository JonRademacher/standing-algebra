(set-option :produce-models true)
(set-logic AUFLIA)

(declare-fun autonomy (Int) Int)

; Keep autonomy within the finite range [0, 100].
(assert (forall ((t Int))
  (and (<= 0 (autonomy t))
       (<= (autonomy t) 100))))

; Collapse definition: autonomy decreases over +2 for some t.
(assert (exists ((t Int))
  (< (autonomy (+ t 2)) (autonomy t))))

(check-sat)
(get-model)
