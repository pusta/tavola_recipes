import type { ReactNode } from "react";

export function Logo({ width = 220 }: { width?: number }) {
  return (
    <>
      <img className="day" src="/brand/logo.svg" width={width} alt="Tavola" />
      <img className="night" src="/brand/logo-reverse.svg" width={width} alt="Tavola" />
    </>
  );
}

/** The introductory screen: the logo and tagline, with whatever the moment needs below. */
export function Welcome({ children }: { children?: ReactNode }) {
  return (
    <main className="welcome">
      <Logo />
      <p className="tagline">Everything worth bringing to the table.</p>
      {children}
    </main>
  );
}
