"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import styles from "@/app/dashboard.module.css";

const PAGES = [
  { href: "/", label: "Mapa ao vivo" },
  { href: "/ml", label: "Painel de ML" },
];

export function SiteNav() {
  const pathname = usePathname();
  return (
    <nav className={styles.siteNav} aria-label="Páginas do BluePoint">
      {PAGES.map((page) => {
        const current = page.href === "/" ? pathname === "/" : pathname.startsWith(page.href);
        return (
          <Link
            key={page.href}
            href={page.href}
            className={styles.siteNavLink}
            aria-current={current ? "page" : undefined}
          >
            {page.label}
          </Link>
        );
      })}
    </nav>
  );
}
