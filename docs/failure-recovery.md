# Failure recovery

```mermaid
flowchart TD
    D[Robot disconnect detected] --> A{Active mission?}
    A -- no --> O[Mark offline]
    A -- yes --> H{Handoff committed?}
    H -- no --> K[Keep prior custodian]
    K --> F[Fail pending handoff]
    H -- yes --> L[Preserve custody ledger]
    F --> R[Return segment to pending]
    L --> R
    R --> E[Filter eligible replacement robots]
    E --> S[Score and assign]
    S --> P[Publish replacement order]
```

Supported cases:

1. Before custody: the unfinished segment is reassigned.
2. During an uncommitted handoff: custody remains with the previous robot and the
   handoff attempt fails.
3. After commit: committed custody is never rolled back; recovery starts from the last
   known handoff waypoint.

FleetRelay never reruns segments already marked completed.

