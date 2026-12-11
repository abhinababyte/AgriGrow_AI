import { useState } from "react";
import { motion } from "framer-motion";
import { Mail, Phone, MapPin, Send, Leaf, Facebook, Twitter, Instagram, Youtube } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Textarea } from "./ui/textarea";
import { useToast } from "@/hooks/use-toast";
import { useLanguage } from "@/i18n/LanguageProvider";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

const socialLinks = [
  { icon: Facebook, href: "#", label: "Facebook" },
  { icon: Twitter, href: "#", label: "Twitter" },
  { icon: Instagram, href: "#", label: "Instagram" },
  { icon: Youtube, href: "#", label: "YouTube" },
];

const ContactFooter = () => {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const { toast } = useToast();
  const { t } = useLanguage();

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setIsSubmitting(true);

    const form = e.target as HTMLFormElement;
    const formData = new FormData(form);
    const name = formData.get("name") as string;
    const email = formData.get("email") as string;
    const message = formData.get("message") as string;

    try {
      const resp = await fetch(`${API_BASE}/api/contact`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, email, message }),
      });

      if (!resp.ok) {
        throw new Error("Failed to submit message");
      }

      toast({
        title: t("contact.sentTitle"),
        description: t("contact.sentDesc"),
      });
      form.reset();
    } catch (err) {
      console.error("[AgriGrow] Contact form error:", err);
      toast({
        title: t("contact.failTitle"),
        description: t("contact.failDesc"),
        variant: "destructive",
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <footer id="contact" className="bg-secondary text-secondary-foreground">
      {/* Contact Section */}
      <div className="py-20">
        <div className="container mx-auto px-4">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.6 }}
            className="text-center mb-16"
          >
            <h2 className="font-heading text-3xl md:text-4xl font-bold mb-4">
              {t("contact.title1")} <span className="text-accent">{t("contact.title2")}</span>
            </h2>
            <p className="text-secondary-foreground/70 max-w-2xl mx-auto">
              {t("contact.subtitle")}
            </p>
          </motion.div>

          <div className="grid lg:grid-cols-2 gap-12 max-w-5xl mx-auto">
            {/* Contact Form */}
            <motion.div
              initial={{ opacity: 0, x: -30 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true }}
              transition={{ duration: 0.6 }}
            >
              <form onSubmit={handleSubmit} className="space-y-6">
                <div className="grid sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium mb-2">{t("contact.name")}</label>
                    <Input
                      type="text"
                      name="name"
                      placeholder={t("contact.namePh")}
                      required
                      className="bg-secondary-light/20 border-secondary-light/30 text-secondary-foreground placeholder:text-secondary-foreground/50"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium mb-2">{t("contact.email")}</label>
                    <Input
                      type="email"
                      name="email"
                      placeholder={t("contact.emailPh")}
                      required
                      className="bg-secondary-light/20 border-secondary-light/30 text-secondary-foreground placeholder:text-secondary-foreground/50"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">{t("contact.message")}</label>
                  <Textarea
                    name="message"
                    placeholder={t("contact.messagePh")}
                    rows={5}
                    required
                    className="bg-secondary-light/20 border-secondary-light/30 text-secondary-foreground placeholder:text-secondary-foreground/50 resize-none"
                  />
                </div>
                <Button
                  type="submit"
                  variant="hero"
                  size="lg"
                  disabled={isSubmitting}
                  className="w-full sm:w-auto"
                >
                  {isSubmitting ? (
                    t("contact.sending")
                  ) : (
                    <>
                      <Send className="w-4 h-4" />
                      {t("contact.send")}
                    </>
                  )}
                </Button>
              </form>
            </motion.div>

            {/* Contact Info */}
            <motion.div
              initial={{ opacity: 0, x: 30 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true }}
              transition={{ duration: 0.6 }}
              className="space-y-8"
            >
              <div>
                <h3 className="font-heading font-semibold text-xl mb-6">
                  {t("contact.infoTitle")}
                </h3>
                <div className="space-y-4">
                  <div className="flex items-start gap-4">
                    <div className="w-10 h-10 rounded-xl bg-accent/20 flex items-center justify-center flex-shrink-0">
                      <Mail className="w-5 h-5 text-accent" />
                    </div>
                    <div>
                      <p className="font-medium">{t("contact.email")}</p>
                      <a
                        href="mailto:support.agrigrowai@gmail.com"
                        className="text-secondary-foreground/70 hover:text-accent transition-colors"
                      >
                        support.agrigrowai@gmail.com
                      </a>
                    </div>
                  </div>
                  <div className="flex items-start gap-4">
                    <div className="w-10 h-10 rounded-xl bg-accent/20 flex items-center justify-center flex-shrink-0">
                      <Phone className="w-5 h-5 text-accent" />
                    </div>
                    <div>
                      <p className="font-medium">{t("contact.phone")}</p>
                      <a
                        href="tel:+1234567890"
                        className="text-secondary-foreground/70 hover:text-accent transition-colors"
                      >
                        +1 (234) 567-890
                      </a>
                    </div>
                  </div>
                  <div className="flex items-start gap-4">
                    <div className="w-10 h-10 rounded-xl bg-accent/20 flex items-center justify-center flex-shrink-0">
                      <MapPin className="w-5 h-5 text-accent" />
                    </div>
                    <div>
                      <p className="font-medium">{t("contact.location")}</p>
                      <p className="text-secondary-foreground/70">
                        {t("contact.locationValue")}
                      </p>
                    </div>
                  </div>
                </div>
              </div>

              {/* Social Links */}
              <div>
                <h4 className="font-medium mb-4">{t("contact.follow")}</h4>
                <div className="flex gap-3">
                  {socialLinks.map((social) => (
                    <motion.a
                      key={social.label}
                      href={social.href}
                      aria-label={social.label}
                      className="w-10 h-10 rounded-xl bg-secondary-light/20 flex items-center justify-center text-secondary-foreground/70 hover:bg-accent hover:text-accent-foreground transition-all duration-300"
                      whileHover={{ scale: 1.1 }}
                      whileTap={{ scale: 0.95 }}
                    >
                      <social.icon className="w-5 h-5" />
                    </motion.a>
                  ))}
                </div>
              </div>
            </motion.div>
          </div>
        </div>
      </div>

      {/* Bottom Bar */}
      <div className="border-t border-secondary-light/20 py-6">
        <div className="container mx-auto px-4">
          <div className="flex flex-col md:flex-row items-center justify-between gap-4">
            {/* Logo */}
            <div className="flex items-center gap-2">
              <Leaf className="w-6 h-6 text-accent" />
              <span className="font-heading font-bold text-lg">
                Agri<span className="text-accent">Grow</span> AI
              </span>
            </div>

            {/* Copyright */}
            <p className="text-sm text-secondary-foreground/60 text-center">
              © {new Date().getFullYear()} {t("contact.copyright")}
            </p>

            {/* Links */}
            <div className="flex gap-6 text-sm">
              <a href="#" className="text-secondary-foreground/60 hover:text-accent transition-colors">
                {t("contact.privacy")}
              </a>
              <a href="#" className="text-secondary-foreground/60 hover:text-accent transition-colors">
                {t("contact.terms")}
              </a>
            </div>
          </div>
        </div>
      </div>
    </footer>
  );
};

export default ContactFooter;
