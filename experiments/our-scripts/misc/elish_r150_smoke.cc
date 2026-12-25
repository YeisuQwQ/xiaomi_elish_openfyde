#include <glib-object.h>
#include <cstdio>
#include <cstring>

#include "re2/re2.h"

static gint on_probe(GObject* object, gint value, gpointer data) {
  return G_IS_OBJECT(object) ? value + *static_cast<const gint*>(data) : -1;
}

static bool match_regex() {
  const RE2 pattern("elish-([0-9]+)");
  int chip = 0;
  return pattern.ok() && RE2::FullMatch("elish-870", pattern, &chip) &&
         chip == 870 && !RE2::FullMatch("elish-870-extra", pattern);
}

static bool emit_signal() {
  const GType type = g_type_register_static_simple(
      G_TYPE_OBJECT, "ElishSmokeObject", sizeof(GObjectClass), nullptr,
      sizeof(GObject), nullptr, static_cast<GTypeFlags>(0));
  auto* object = G_OBJECT(g_object_new(type, nullptr));
  const guint signal = g_signal_new(
      "elish-probe", type, G_SIGNAL_RUN_LAST, 0, nullptr, nullptr,
      g_cclosure_marshal_generic, G_TYPE_INT, 1, G_TYPE_INT);
  gint bias = 23;
  gint result = 0;
  const gulong handler = g_signal_connect(object, "elish-probe", G_CALLBACK(on_probe), &bias);
  g_signal_emit(object, signal, 0, 19, &result);
  g_object_unref(object);
  return signal != 0 && handler != 0 && result == 42;
}

int main(int argc, char** argv) {
  if (argc != 2) return 2;
  if (std::strcmp(argv[1], "re2") == 0 && match_regex()) {
    std::puts("RE2 matched, captured 870, and rejected a non-match");
    return 0;
  }
  if (std::strcmp(argv[1], "gobject") == 0 && emit_signal()) {
    std::puts("GObject generic signal callback returned 42");
    return 0;
  }
  return 1;
}
