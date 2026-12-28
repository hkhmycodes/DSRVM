# Published APKeep, Flash, and Tulkun results

Wen et al. measured all three tools in *Scaling Data Plane Verification via Parallelization* (APNet 2024). The tables below transcribe the baseline columns. Runtime includes model construction and analysis. Memory denotes model size as defined in the paper. Values are averages of five runs. The authors used an Intel Xeon Platinum 8336C server with 128 cores and 512 GB of RAM. Flash ran with 64 threads. Their APKeep implementation came from the Flash artifact. Flash and APKeep checked loop freedom. Tulkun checked all-pairs reachability. [Wen et al., §5, Tables 2–3](https://anubhavnidhi.github.io/papers/rangeset.pdf#page=5)

## Runtime in seconds

| Dataset | Flash | APKeep | Tulkun |
| --- | ---: | ---: | ---: |
| Airtel | 2.76 | 32.99 | 1206 |
| Internet2 | 0.55 | 5.54 | 1.46 |
| Stanford | 0.25 | 1.00 | 1.63 |
| PDC1 | 1.13 | 14.73 | 4.01 |
| PDC2 | 6.26 | 243.24 | Timeout |
| PDC3 | 18.89 | 1629.83 | Timeout |
| PDC4 | 3002 | Timeout | Timeout |

## Reported model memory in GB

| Dataset | Flash | APKeep | Tulkun |
| --- | ---: | ---: | ---: |
| Airtel | 4.23 | 1.26 | 3.91 |
| Internet2 | 0.99 | 0.30 | 0.68 |
| Stanford | 1.01 | 0.11 | 0.62 |
| PDC1 | 2.04 | 0.48 | 1.54 |
| PDC2 | 5.56 | 1.16 | Timeout |
| PDC3 | 7.10 | 2.93 | Timeout |
| PDC4 | 93.51 | Timeout | Timeout |

The timeout cutoff was one hour. PDC1–PDC4 were private data-center datasets. Airtel, Internet2, and Stanford were public. [Wen et al., §5](https://anubhavnidhi.github.io/papers/rangeset.pdf#page=5)

## Additional published measurements

| Source | Workload | Result |
| --- | --- | --- |
| [APKeep artifact sample](https://github.com/XJTU-NetVerify/apkeep#run-apkeep) | Stanford update stream | 9,052 updates, 865 ms total, 95.564 µs mean update time |
| [Flash, §5.4 and Figure 12](https://qiaoxiang.me/files/flash-sigcomm22.pdf#page=12) | All-pairs ToR reachability, one LNet shortest-path subspace verifier, per batch | 0.58 ms median, 0.84 ms mean, 4.74 ms p99 |
| [Tulkun, §9.2](https://qiaoxiang.me/files/tulkun-sigcomm23.pdf#page=10) | Internet2 testbed, hop-bounded all-pairs reachability with loop and blackhole constraints | 0.99 s for the initial burst and 5.42 ms at p80 over 10,000 incremental updates |

Use these values as prior work. Calculating DSRVM speedups requires runs with the same forwarding inputs, properties, timing boundaries, and CPU allocation. The DSRVM runner measures process peak RSS. The memory table above reports model size.
