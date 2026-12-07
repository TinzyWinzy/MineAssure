# ADR-003 Language and RPC boundaries, Rust and tRPC

Date 2026-12-08. Status accepted. Owner Nexus Agronomics. Scope MineAssure API, web and assurance core.

## Context

The stack is a Python FastAPI API, a React TypeScript web client and a Python assurance core at `packages/mineassure-assurance`. The question is whether to adopt Rust, tRPC or both.

## Decision, tRPC

tRPC is not adopted. It requires a TypeScript server and a TypeScript client so that types flow end to end. The MineAssure server is Python.

The alternatives were considered.

1. A TypeScript rewrite of the API. Rejected. It discards a tested financial engine, 170 API tests and the Python assurance core, for no measured product benefit.
2. A TypeScript BFF in front of FastAPI. Rejected for now. It adds a hop, a second contract and a deployment surface to obtain type safety that can be generated from the existing OpenAPI document.
3. Generate the TypeScript client from OpenAPI. Adopted. The API schema is the single source of truth and the frontend gets typed requests without a second server.

tRPC is reconsidered only if a genuine TypeScript service becomes part of the architecture, for example a separate web BFF with its own domain logic.

## Decision, Rust

Rust is not adopted for the API or the web client. It is adopted as an optional second implementation of the assurance core, beginning as a spike at `packages/assurance-rs`.

The reasons are distribution and assurance, not speed.

1. The measured bottleneck is persistence, 1,000 lines in 11.85 seconds including locks, allocations and snapshots. The pure engine is not the constraint, so a Rust rewrite would not improve the product now.
2. A conformance certified core in a second language can be embedded by vendors who cannot run Python, for example an ERP extension, a fleet platform or a native desktop audit tool.
3. Two independent implementations of one specification are harder to replicate than one. The JSON snapshot format and the invariant suite are the shared contract, and disagreement between implementations is a defect in the specification.

## Rules

1. The Python core remains the reference implementation until the Rust implementation passes the full conformance suite.
2. The Rust crate has no dependencies until a concrete need is proven. Exact integer arithmetic is used for money and quantities.
3. No Rust in the request path without a measured bottleneck that the Python service cannot meet.
4. No tRPC without a TypeScript server that owns real domain logic.

## Consequences

- The frontend keeps a plain REST client today. An OpenAPI generated type file is the next improvement.
- A Rust SDK becomes a licensing mode only when a licensee needs it. Building it before that is speculation.
- Cross-language conformance becomes a certification asset, and it requires a maintained fixture set.

## Exit criteria

- Rust is promoted when a named licensee requires an embeddable core and the crate passes the conformance suite.
- tRPC is revisited when a TypeScript service exists for reasons other than type generation.
