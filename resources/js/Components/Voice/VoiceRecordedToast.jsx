import React, { useEffect } from 'react';
import { createPortal } from 'react-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { CheckCircleIcon as CheckCircle2, XMarkIcon as X } from '@heroicons/react/24/solid';

const DURATION_MS = 5000;

/**
 * Pop up setelah rekaman suara selesai diambil.
 * `recordedAt` diisi waktu rekaman selesai (Date.now()) dan null untuk menutup, sehingga rekam ulang memunculkannya lagi.
 * Dipasang ke body karena panel pembungkusnya memakai transform/backdrop-filter yang membuat `fixed` meleset.
 */
export default function VoiceRecordedToast({ recordedAt, nextStep, onClose }) {
    useEffect(() => {
        if (!recordedAt) return;
        const t = setTimeout(onClose, DURATION_MS);
        return () => clearTimeout(t);
    }, [recordedAt]);

    return createPortal(
        <div role="status" aria-live="polite" className="fixed top-6 inset-x-0 z-[200] flex justify-center px-4 pointer-events-none font-inter">
            <AnimatePresence>
                {recordedAt && (
                    <motion.div
                        key={recordedAt}
                        initial={{ opacity: 0, y: -30, scale: 0.95 }}
                        animate={{ opacity: 1, y: 0, scale: 1 }}
                        exit={{ opacity: 0, y: -20, scale: 0.97 }}
                        transition={{ type: 'spring', stiffness: 320, damping: 26 }}
                        className="pointer-events-auto w-full max-w-sm flex items-center gap-4 p-5 rounded-3xl bg-teal-600 text-white shadow-2xl shadow-teal-900/30"
                    >
                        <CheckCircle2 className="w-10 h-10 shrink-0" />
                        <div className="flex-1">
                            <p className="text-base font-black leading-tight">Suara berhasil direkam</p>
                            {nextStep && <p className="text-xs font-semibold text-teal-50 mt-1 leading-snug">{nextStep}</p>}
                        </div>
                        <button type="button" onClick={onClose} aria-label="Tutup" className="p-1 rounded-full hover:bg-white/20 transition-colors">
                            <X className="w-5 h-5" />
                        </button>
                    </motion.div>
                )}
            </AnimatePresence>
        </div>,
        document.body
    );
}
