import { useEffect, useRef } from "react";
import { useLocation, useNavigationType } from "react-router-dom";

/**
 * Scrolls the main window to the top on forward/replace route transitions,
 * preserving browser scroll position on back/forward (POP) navigation and
 * ignoring query-parameter/filter changes on the same pathname.
 */
export const ScrollToTop = () => {
  const { pathname } = useLocation();
  const navigationType = useNavigationType();
  const prevPathnameRef = useRef(pathname);

  useEffect(() => {
    if (prevPathnameRef.current !== pathname) {
      prevPathnameRef.current = pathname;
      if (navigationType !== "POP") {
        window.scrollTo({ top: 0, behavior: "auto" });
      }
    }
  }, [pathname, navigationType]);

  return null;
};
