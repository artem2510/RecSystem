import { useEffect } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import { Layout, RequireAuth } from "./components/Layout";
import { EmptyState } from "./components/ui";
import AccountPage from "./pages/Account";
import AdminPage from "./pages/Admin";
import { LoginPage, RegisterPage } from "./pages/Auth";
import CatalogPage from "./pages/Catalog";
import CheckoutPage from "./pages/Checkout";
import DiscoverPage from "./pages/Discover";
import LabPage from "./pages/Lab";
import LandingPage from "./pages/Landing";
import MoviePage from "./pages/Movie";
import OnboardingPage from "./pages/Onboarding";
import PremiumPage from "./pages/Premium";
import ProfilePage from "./pages/Profile";
import TogetherPage from "./pages/Together";

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

export default function App() {
  return (
    <>
      <ScrollToTop />
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<LandingPage />} />
          <Route path="login" element={<LoginPage />} />
          <Route path="register" element={<RegisterPage />} />
          <Route path="catalog" element={<CatalogPage />} />
          <Route path="movie/:id" element={<MoviePage />} />
          <Route path="lab" element={<LabPage />} />
          <Route path="onboarding" element={<RequireAuth allowOnboarding><OnboardingPage /></RequireAuth>} />
          <Route path="discover" element={<RequireAuth><DiscoverPage /></RequireAuth>} />
          <Route path="together" element={<RequireAuth><TogetherPage /></RequireAuth>} />
          <Route path="profile" element={<RequireAuth><ProfilePage /></RequireAuth>} />
          <Route path="premium" element={<PremiumPage />} />
          <Route path="checkout/:id" element={<RequireAuth><CheckoutPage /></RequireAuth>} />
          <Route path="account" element={<RequireAuth><AccountPage /></RequireAuth>} />
          <Route path="admin" element={<RequireAuth role="admin"><AdminPage /></RequireAuth>} />
          <Route
            path="*"
            element={
              <div className="container-page py-24">
                <EmptyState title="Сторінку не знайдено" text="Можливо, посилання застаріло." action={<Link to="/" className="btn-ghost">На головну</Link>} />
              </div>
            }
          />
        </Route>
      </Routes>
    </>
  );
}
