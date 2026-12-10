"""Seeded-defect evaluation of the blind Verify agent.

* :mod:`.seeder`  defect classes and case planning; mutates LabelSpecs BEFORE rendering to simulate
                  human artwork errors (ground truth is written here and read only by the scorer)
* :mod:`.runner`  renders clean and defective labels for several ERP lots per variant, runs the
                  blind verifier on the artifact bytes + job ticket only, measures throughput
* :mod:`.scorer`  joins ground truth with verifier outputs: recall per class with exact
                  Clopper-Pearson bounds, false alarms on clean labels, precision, misses
* :mod:`.charts`  presentation charts (docs/charts/)

``labeltwin.verify`` never imports this package (enforced by a test).
"""
