"""Platform abstractions (portability phase X1).

One place for the things that differ between operating systems: locations, child-process supervision, GPU
detection and the system speech engine. In 1.0.0 these modules reproduce the existing Windows behaviour exactly;
other platforms keep the fallbacks that already existed. No new platform is supported by this package on its own
(see docs/technical/PORTABILITY.md).
"""
