// Where the page starts.
import './styles/index.css'
import {QueryClientProvider} from '@tanstack/react-query'
import {createRoot} from 'react-dom/client'
import {RouterProvider} from 'react-router'
import {client} from './api/queries'
import {router} from './routes'

createRoot(document.getElementById('page')!).render(<QueryClientProvider client={client}><RouterProvider router={router} /></QueryClientProvider>)
