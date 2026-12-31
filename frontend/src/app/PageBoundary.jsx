// Bir sayfa çizilirken hata olursa yalnız sayfa alanı hata gösterir; menü kullanılmaya devam eder.
import { Component } from "react";
import { Message } from "../components/messages.jsx";
import { Header } from "../components/ui.jsx";

export const PageError = ({ error }) => <><Header title="Sayfa açılamadı" /><Message kind="error" text={error.message} /></>;

export default class PageBoundary extends Component {
  state = { error: null };

  static getDerivedStateFromError(error) {
    return { error };
  }

  render() {
    return this.state.error ? <PageError error={this.state.error} /> : this.props.children;
  }
}
